"""Create the Python environment for the video-transcript skill and print its interpreter.

  python setup_env.py              # safe to run every time: returns at once when the environment is ready
  python setup_env.py --cpu        # do not install the NVIDIA libraries
  python setup_env.py --dir D:/envs/video-transcript

Run the other scripts with the interpreter printed on the last line (PYTHON=...).
Needs only the standard library, so any Python 3.8+ (or uv) can run it.
"""
import argparse, os, shutil, subprocess, sys

# Not a temp folder: temp cleaners delete files from an environment and leave it half broken.
DEFAULT = os.path.join(os.path.expanduser("~"), ".cache", "video-transcript", "venv")


def run(cmd):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd).returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=DEFAULT, help=f"environment folder (default: {DEFAULT})")
    ap.add_argument("--cpu", action="store_true", help="skip the NVIDIA GPU libraries")
    ap.add_argument("--recreate", action="store_true", help="rebuild the environment even if it looks fine")
    args = ap.parse_args()
    env = os.path.abspath(os.path.expanduser(args.dir))
    py = os.path.join(env, "Scripts", "python.exe") if os.name == "nt" else os.path.join(env, "bin", "python")

    smi = shutil.which("nvidia-smi")
    gpu = bool(not args.cpu and sys.platform != "darwin" and smi
               and subprocess.run([smi], capture_output=True).returncode == 0)
    check = "import faster_whisper, imageio_ffmpeg, numpy"
    if gpu:
        check += "; import importlib.util as u; assert u.find_spec('nvidia.cublas') and u.find_spec('nvidia.cudnn')"

    ready = os.path.exists(py) and subprocess.run([py, "-c", check], capture_output=True).returncode == 0
    if args.recreate or not ready:
        os.makedirs(os.path.dirname(env), exist_ok=True)
        pkgs = ["faster-whisper>=1.1", "imageio-ffmpeg"]
        if gpu:  # CTranslate2 4.5+ needs CUDA 12 cuBLAS and cuDNN 9; the wheels avoid a system-wide CUDA install
            pkgs += ["nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*"]
        uv = shutil.which("uv")
        if uv:  # uv brings its own Python 3.12, so a too-new system Python is not a problem
            rc = run([uv, "venv", "--python", "3.12", "--clear", env]) or run([uv, "pip", "install", "--python", py] + pkgs)
        else:
            import venv
            print(f"+ creating {env} with Python {sys.version.split()[0]}", flush=True)
            venv.create(env, with_pip=True, clear=True)
            rc = run([py, "-m", "pip", "install"] + pkgs)
        if rc or subprocess.run([py, "-c", check]).returncode:
            sys.exit("SETUP FAILED. Most common cause: no ready-made packages for this Python version "
                     f"({sys.version.split()[0]}). Install uv (https://docs.astral.sh/uv/) or Python 3.10-3.12 "
                     "and run setup_env.py again. See references/troubleshooting.md.")
    print(f"GPU={'nvidia' if gpu else 'none (CPU mode)'}")
    print(f"PYTHON={py}")


if __name__ == "__main__":
    main()
