import logging
import threading
from functools import wraps

from init import app, db
from util import config, v2_util
from util.schedule_util import schedule_job
from v2ray.models import Inbound

__lock = threading.Lock()
__v2_config_changed = True


def mark_v2_config_changed():
    global __v2_config_changed
    with __lock:
        __v2_config_changed = True


def v2_config_change(func):
    @wraps(func)
    def inner(*args, **kwargs):
        result = func(*args, **kwargs)
        succeeded = getattr(result, 'status_code', 200) < 400
        if succeeded and hasattr(result, 'get_json'):
            payload = result.get_json(silent=True)
            if isinstance(payload, dict) and payload.get('success') is False:
                succeeded = False
        if succeeded:
            mark_v2_config_changed()
        return result
    return inner


def check_v2_config_job():
    global __v2_config_changed
    with __lock:
        if not __v2_config_changed:
            return
        try:
            # Scheduler callbacks run outside request context; Flask-SQLAlchemy
            # requires an application context for database access.
            with app.app_context():
                v2_config = v2_util.gen_v2_config_from_db()
                if v2_util.write_v2_config(v2_config):
                    __v2_config_changed = False
        except Exception:
            logging.exception('Failed to synchronize V2Ray configuration')


def traffic_job():
    with __lock:
        with app.app_context():
            try:
                if not v2_util.is_running():
                    return
                traffics = v2_util.get_inbounds_traffic()
                if not traffics:
                    return
                for traffic in traffics:
                    tag = traffic.get('tag')
                    if not tag:
                        continue
                    upload = int(traffic.get('uplink', 0) or 0)
                    download = int(traffic.get('downlink', 0) or 0)
                    Inbound.query.filter_by(tag=tag).update({
                        'up': Inbound.up + upload,
                        'down': Inbound.down + download
                    })
                db.session.commit()
            except Exception:
                db.session.rollback()
                logging.exception('Failed to update inbound traffic')


def init():
    schedule_job(check_v2_config_job, config.get_v2_config_check_interval())
    schedule_job(traffic_job, config.get_traffic_job_interval())
