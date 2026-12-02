"""Configure Razorpay test payments with a hidden secret prompt."""
import argparse
import getpass
import os
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / 'backend' / '.env'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Show readiness without revealing keys')
    args = parser.parse_args()
    if not ENV_FILE.exists():
        raise SystemExit('Create backend/.env from backend/.env.example first.')
    content = ENV_FILE.read_text(encoding='utf-8-sig')
    values = dict(line.split('=', 1) for line in content.splitlines()
                  if '=' in line and not line.lstrip().startswith('#'))
    if args.check:
        key = values.get('RAZORPAY_KEY_ID', '')
        print('Payment mode: ' + ('test' if key.startswith('rzp_test_') else 'live' if key.startswith('rzp_live_') else 'not configured'))
        print('Key Secret configured: ' + str(bool(values.get('RAZORPAY_KEY_SECRET', '').strip())))
        return
    if not shutil.which('docker'):
        raise SystemExit('Start Docker Desktop and retry.')
    print('Select Test Mode in Razorpay Dashboard, then generate API keys.')
    key = input('Razorpay Test Key ID (starts with rzp_test_): ').strip()
    if not re.fullmatch(r'rzp_test_[A-Za-z0-9]+', key):
        raise SystemExit('Use a Test Mode Key ID. Live keys are not enabled by this setup command.')
    secret = getpass.getpass('Razorpay Key Secret (hidden): ').strip()
    if not secret or len(secret) > 512 or any(c.isspace() or c in "'\"\\$#" for c in secret):
        raise SystemExit('Invalid secret format. Copy the generated Key Secret again. Settings were not changed.')
    updates = {'RAZORPAY_KEY_ID': key, 'RAZORPAY_KEY_SECRET': secret}
    lines = [line for line in content.splitlines() if line.split('=', 1)[0].strip() not in updates]
    lines.extend(f'{name}={value}' for name, value in updates.items())
    ENV_FILE.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    compose = ['docker', 'compose', '--env-file', 'backend/.env', '-f', 'compose.yaml']
    process_env = {**os.environ, **updates}
    if values.get('SMTP_PASSWORD', '').strip():
        compose += ['-f', 'compose.smtp.yaml']
        process_env.update({name: value for name, value in values.items() if name.startswith('SMTP_')})
    subprocess.run([*compose, 'config', '--quiet'], cwd=ROOT, env=process_env, check=True)
    subprocess.run([*compose, 'up', '-d', '--no-deps', 'backend'], cwd=ROOT, env=process_env, check=True)
    print('Test payment keys saved privately. Wait for backend startup, then retry checkout.')
    print('Test Mode uses simulated payments. No real money is transferred.')


if __name__ == '__main__':
    main()
