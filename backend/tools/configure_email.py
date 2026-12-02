"""Enable Gmail OTP delivery without putting the App Password in shell history."""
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
    parser.add_argument('--check', action='store_true', help='Check readiness without changing settings')
    args = parser.parse_args()
    if not ENV_FILE.exists():
        raise SystemExit('Create backend/.env from backend/.env.example first.')
    content = ENV_FILE.read_text(encoding='utf-8-sig')
    values = dict(line.split('=', 1) for line in content.splitlines()
                  if '=' in line and not line.lstrip().startswith('#'))
    if args.check:
        print('Registration: email OTP + password; returning login: email + password')
        print('SMTP App Password: ' + ('configured' if values.get('SMTP_PASSWORD', '').strip() else 'missing'))
        print('Real inbox delivery also requires the compose.smtp.yaml override.')
        return
    if not shutil.which('docker'):
        raise SystemExit('Install/start Docker Desktop and retry.')
    email = input('Sender Gmail address [amankumar.cse.iot@gmail.com]: ').strip() or 'amankumar.cse.iot@gmail.com'
    if not re.fullmatch(r'[A-Za-z0-9._%+-]+@gmail\.com', email, re.IGNORECASE):
        raise SystemExit('Enter a valid Gmail sender address.')
    print('Use a Google App Password, not your normal Google password.')
    password = ''.join(getpass.getpass('Google App Password (hidden): ').split())
    if not re.fullmatch(r'[A-Za-z]{16}', password):
        raise SystemExit('Expected a 16-letter Google App Password. Settings were not changed.')
    updates = {
        'SMTP_HOST': 'smtp.gmail.com', 'SMTP_PORT': '587',
        'SMTP_STARTTLS': 'true', 'SMTP_USERNAME': email,
        'SMTP_PASSWORD': password, 'SMTP_FROM': f'Clothify <{email}>',
    }
    lines = [line for line in content.splitlines()
             if line.split('=', 1)[0].strip() not in updates]
    lines.extend(f'{key}={value}' for key, value in updates.items())
    ENV_FILE.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    # Explicit environment avoids stale shell SMTP settings overriding the file.
    process_env = {**os.environ, **updates}
    compose = ['docker', 'compose', '--env-file', 'backend/.env',
               '-f', 'compose.yaml', '-f', 'compose.smtp.yaml']
    subprocess.run([*compose, 'config', '--quiet'], cwd=ROOT, env=process_env, check=True)
    subprocess.run([*compose, 'up', '-d', 'backend'], cwd=ROOT, env=process_env, check=True)
    print('Gmail SMTP enabled. Request a code from the Clothify login page to verify delivery.')
    print('For future restarts, keep using both Compose files; base Compose uses Mailpit.')


if __name__ == '__main__':
    main()
