"""Entry point of the Suba folder GUI.

Each file is synced in a child process of this same program (--suba-worker), so
one bad file can't take the window down.  Qt is imported only for the window:
the workers, and the processes suba starts to decode audio, don't need it.
"""

import multiprocessing
import sys

import gui_core

if __name__ == "__main__":
    gui_core.ensure_output_streams()  # before a child process starts its work
    multiprocessing.freeze_support()
    gui_core.add_app_folder_to_path()
    if len(sys.argv) == 3 and sys.argv[1] == "--suba-worker":
        sys.exit(gui_core.run_worker(sys.argv[2]))
    import gui_window

    sys.exit(gui_window.run())
