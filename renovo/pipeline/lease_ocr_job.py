"""Start the lease OCR Docker job for a county (same as ocr_pre1993/start_lease_ocr.bat).

    python -m pipeline.lease_ocr_job 48317
"""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
KIT = os.path.join(ROOT, "ocr_pre1993")


def main():
    fips = sys.argv[1] if len(sys.argv) > 1 else ""
    workers = max(1, (os.cpu_count() or 2) - 1)
    subprocess.run(["docker", "stop", "lgs-ocr"], capture_output=True)
    subprocess.run(["docker", "build", "-t", "lgs-ocr", KIT], check=True)
    subprocess.run(["docker", "rm", "-f", "lgs-lease-ocr"], capture_output=True)
    subprocess.run(["docker", "run", "-d", "--name", "lgs-lease-ocr", "-e", "WORKERS=%d" % workers, "-e", "COUNTY=%s" % fips,
                    "-v", "%s:/lgs:ro" % os.path.join(ROOT, "data", "raw", "LGS"), "lgs-ocr", "python", "/app/ocr_leases.py"], check=True)
    print("Lease OCR running (docker logs -f lgs-lease-ocr). The pre-1993 book OCR is paused; restart it with ocr_pre1993/start_ocr.bat.")


if __name__ == "__main__":
    main()
