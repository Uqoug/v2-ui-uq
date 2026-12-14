import logging
import subprocess


def exec_cmd(cmd, timeout=10):
    """Run a configured system command without timer races or pipe deadlocks."""
    try:
        process = subprocess.Popen(
            ['sh', '-c', cmd],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        try:
            output, _ = process.communicate(timeout=max(float(timeout), 0.1))
        except subprocess.TimeoutExpired:
            process.kill()
            output, _ = process.communicate()
            logging.warning('Command timed out after %s seconds: %s', timeout, cmd)
            return output.decode('utf-8', errors='replace'), -1
        return output.decode('utf-8', errors='replace'), process.returncode
    except (OSError, TypeError, ValueError) as exc:
        logging.exception('Failed to execute command: %s', exc)
        return '', -1
