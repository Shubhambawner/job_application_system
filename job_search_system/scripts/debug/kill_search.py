import os
import signal
import subprocess

def kill_search_chrome():
    cmd = 'wmic process where "CommandLine like \'%--remote-debugging-port=9223%\'" get ProcessId'
    try:
        out = subprocess.check_output(cmd, shell=True).decode()
        pids = [int(line.strip()) for line in out.splitlines() if line.strip().isdigit()]
        for pid in pids:
            try:
                subprocess.run(f"taskkill /F /PID {pid}", shell=True, check=True)
                print(f"Terminated PID: {pid}")
            except Exception as e:
                print(f"Error killing {pid}: {e}")
        if not pids:
            print("No process found on port 9223.")
    except Exception as e:
        print(f"WMIC error: {e}")

if __name__ == '__main__':
    kill_search_chrome()
