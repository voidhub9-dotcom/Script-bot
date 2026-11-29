import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config, load_env

load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
config = Config.from_env()
print("datadir:", config.data_dir)
root = os.path.join(config.data_dir, "sessions")
try:
    print("sessions:", sorted(os.listdir(root))[:10])
except Exception as exc:
    print("nosessions", exc)
