"""Start the API on the hosting provider's assigned port after migrations."""
import os
import subprocess
import sys


def main():
    subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], check=True)
    if os.environ.get('SEED_ON_START', 'true').lower() in {'true', '1', 'yes'}:
        subprocess.run([sys.executable, '-m', 'app.seed'], check=True)
    port = int(os.environ.get('PORT', '8000'))
    if not 1 <= port <= 65535:
        raise SystemExit('PORT must be between 1 and 65535.')
    os.execvp(sys.executable, [sys.executable, '-m', 'uvicorn', 'app.main:app',
                            '--host', '0.0.0.0', '--port', str(port)])


if __name__ == '__main__':
    main()
