import codecs
import json
import logging
import os
import re
import sys
import tempfile
from enum import Enum
from threading import Timer

from util import config, list_util, cmd_util, server_info, file_util
from v2ray.exceptions import V2rayException
from v2ray.models import Inbound


class Protocols(Enum):
    VMESS = 'vmess'
    SHADOWSOCKS = 'shadowsocks'
    DOKODEMO = 'dokodemo-door'
    SOCKS = 'socks'
    HTTP = 'http'


def gen_v2_config_from_db():
    inbounds = Inbound.query.filter_by(enable=True).all()
    generated_inbounds = [inbound.to_v2_json() for inbound in inbounds]
    template = json.loads(config.get_v2_template_config())
    if not isinstance(template, dict) or not isinstance(template.get('inbounds'), list):
        raise ValueError('Invalid V2Ray template: inbounds must be a list')
    template['inbounds'].extend(generated_inbounds)
    return template


def read_v2_config():
    try:
        path = config.get_v2_config_path()
        if not os.path.isfile(path):
            return None
        with open(path, encoding='utf-8') as config_file:
            return config_file.read()
    except (OSError, UnicodeError) as exc:
        logging.error('An error occurred while reading the V2Ray configuration file: %s', exc)
        return None


def write_v2_config(v2_config):
    serialized = json.dumps(
        v2_config, ensure_ascii=False, sort_keys=True, indent=2,
        separators=(',', ': ')
    )
    path = config.get_v2_config_path()
    if read_v2_config() == serialized:
        return True

    directory = os.path.dirname(path) or '.'
    temporary_path = None
    try:
        # Validate before touching the active configuration.
        json.loads(serialized)
        file_util.mkdirs(directory)
        with tempfile.NamedTemporaryFile(
            mode='w', encoding='utf-8', dir=directory,
            prefix='.v2-ui-', suffix='.tmp', delete=False
        ) as config_file:
            temporary_path = config_file.name
            config_file.write(serialized)
            config_file.flush()
            os.fsync(config_file.fileno())

        os.replace(temporary_path, path)
        temporary_path = None
        restart(True)
        return True
    except Exception:
        logging.exception('An error occurred while writing the V2Ray configuration file')
        return False
    finally:
        if temporary_path and os.path.exists(temporary_path):
            try:
                os.remove(temporary_path)
            except OSError:
                logging.warning('Could not remove temporary config file: %s', temporary_path)


def __get_api_address_port():
    template_config = json.loads(config.get_v2_template_config())
    inbounds = template_config['inbounds']
    api_inbound = list_util.get(inbounds, 'tag', 'api')
    if not api_inbound:
        raise ValueError('V2Ray template does not contain an api inbound')
    return api_inbound['listen'], int(api_inbound['port'])


def __get_stat_code():
    return server_info.get_status().get('v2', {}).get('code', 2)


def is_running():
    return __get_stat_code() == 0


def restart(now=False):
    def run():
        cmd_util.exec_cmd(config.get_v2_restart_cmd())
    if now:
        run()
    else:
        Timer(3, run).start()


def start():
    if is_running():
        raise V2rayException('v2ray already running')
    Timer(3, lambda: cmd_util.exec_cmd(config.get_v2_start_cmd())).start()


def stop():
    if not is_running():
        raise V2rayException('v2ray has stopped')
    Timer(3, lambda: cmd_util.exec_cmd(config.get_v2_stop_cmd())).start()


try:
    __api_address, __api_port = __get_api_address_port()
    if not __api_address or __api_address == '0.0.0.0':
        __api_address = '127.0.0.1'
except Exception as exc:
    logging.error('Failed to open V2Ray API; check the panel settings: %s', exc)
    sys.exit(-1)

__traffic_pattern = re.compile(
    r'stat:\s*<\s*name:\s*"inbound>>>(?P<tag>[^>]+)>>>traffic>>>'
    r'(?P<type>uplink|downlink)"(\s*value:\s*(?P<value>\d+))?'
)
__v2ctl_cmd = config.get_v2ctl_cmd_path()


def __get_v2ray_api_cmd(address, service, method, pattern, reset):
    return '%s api --server=%s:%d %s.%s \'pattern: "%s" reset: %s\'' % (
        __v2ctl_cmd, address or __api_address, __api_port,
        service, method, pattern, reset
    )


def get_inbounds_traffic(reset=True):
    if __api_port < 0:
        logging.warning('V2Ray API port is not configured')
        return None
    cmd = __get_v2ray_api_cmd(
        __api_address, 'StatsService', 'QueryStats', '',
        'true' if reset else 'false'
    )
    result, code = cmd_util.exec_cmd(cmd)
    if code != 0:
        logging.warning('V2Ray API returned exit code %d', code)
        return None

    inbounds = {}
    for match in __traffic_pattern.finditer(result):
        tag = match.group('tag')
        try:
            tag = codecs.getdecoder('unicode_escape')(tag)[0]
            tag = tag.encode('ISO8859-1').decode('utf-8')
        except (UnicodeError, LookupError):
            pass
        if tag == 'api':
            continue
        traffic_type = match.group('type')
        value = int(match.group('value') or 0)
        inbound = inbounds.setdefault(tag, {'tag': tag, 'uplink': 0, 'downlink': 0})
        inbound[traffic_type] = value
    return list(inbounds.values())
