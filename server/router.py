from flask import jsonify, request
from flask.blueprints import Blueprint
from flask_babel import gettext

from base.models import Msg, User
from init import db
from util import server_info, config, v2_jobs, file_util

server_bp = Blueprint('server', __name__, url_prefix='/server')


@server_bp.route('/status', methods=['GET'])
def status():
    result = server_info.get_status()
    return jsonify(result)


@server_bp.route('/settings', methods=['GET'])
def settings():
    sets = config.all_settings()
    return jsonify([s.to_json() for s in sets])


@server_bp.route('/setting/update/<int:setting_id>', methods=['POST'])
def update_setting(setting_id):
    key = request.form.get('key', '')
    name = request.form.get('name', '')
    value = request.form.get('value', '')
    value_type = request.form.get('value_type', 'text')
    if key in ('cert_file', 'key_file'):
        if value and not file_util.is_file(value):
            return jsonify(Msg(False, gettext(u'File <%(file)s> does not exist.', file=value)))
    config.update_setting(setting_id, key, name, value, value_type)
    if key == 'v2_template_config':
        v2_jobs.mark_v2_config_changed()
    return jsonify(Msg(True, gettext('update success, please determine if you need to restart the panel.')))


@server_bp.route('/user/update', methods=['POST'])
def update_user():
    old_username = request.form.get('old_username', '')
    old_password = request.form.get('old_password', '')
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    if not username or not password:
        return jsonify(Msg(False, gettext('username or password cannot be empty')))

    user = User.query.filter_by(username=old_username).first()
    if not user or not user.check_password(old_password):
        db.session.rollback()
        return jsonify(Msg(False, gettext('old username or old password wrong')))

    user.username = username
    user.set_password(password)
    db.session.commit()
    return jsonify(Msg(True, gettext('update success')))
