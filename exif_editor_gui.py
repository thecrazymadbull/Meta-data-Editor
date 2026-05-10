"""
EXIF Editor GUI — single file or batch mode.

Looks for exiftool in:
  1. Same folder as this script / frozen exe
  2. Current working directory
  3. System PATH
Accepts exiftool.exe, exiftool(-k).exe, or exiftool on macOS/Linux.
"""

import subprocess, sys, os, tkinter as tk
from tkinter import filedialog, messagebox, ttk

# (Label, list of exiftool flags to write, placeholder/example, read tag)
# Numeric tags must be written to multiple groups so DNG/RAW + JPG all update.
FIELDS = [
    ("Camera Make",   ["-EXIF:Make=",          "-IFD0:Make="],                    "e.g. Canon",   "-Make"),
    ("Camera Model",  ["-EXIF:Model=",         "-IFD0:Model="],                   "e.g. EOS R5",  "-Model"),
    ("F-Stop",        ["-EXIF:FNumber=",       "-EXIF:ApertureValue="],           "e.g. 2.8",     "-FNumber"),
    ("Exposure Time", ["-EXIF:ExposureTime=",  "-EXIF:ShutterSpeedValue="],       "e.g. 1/200",   "-ExposureTime"),
    ("ISO Speed",     ["-EXIF:ISO=",           "-EXIF:ISOSpeedRatings="],         "e.g. 400",     "-ISO"),
    ("Focal Length",  ["-EXIF:FocalLength=",   "-EXIF:FocalLengthIn35mmFormat="], "e.g. 50",      "-FocalLength"),
]

READ_TAGS = [f[3] for f in FIELDS]


def app_dir():
    """Folder containing this script or the frozen exe."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def find_exiftool():
    candidates = ["exiftool.exe", "exiftool(-k).exe", "exiftool"]
    search_dirs = [app_dir(), os.getcwd()]
    search_dirs += os.environ.get("PATH", "").split(os.pathsep)
    for d in search_dirs:
        if not d:
            continue
        for name in candidates:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    return None


class App:
    def __init__(self, root):
        self.root = root
        root.title("EXIF Editor")
        root.geometry("560x640")

        self.exiftool = find_exiftool()
        self.files = []  # list of paths (1 = single mode, >1 = batch)
        self.entries = {}

        # File picker row
        top = tk.Frame(root, padx=10, pady=10)
        top.pack(fill="x")
        tk.Button(top, text="Open File", command=self.open_file, width=12).pack(side="left")
        tk.Button(top, text="Open Files (Batch)", command=self.open_files, width=18).pack(side="left", padx=5)
        tk.Button(top, text="Open Folder", command=self.open_folder, width=14).pack(side="left", padx=5)

        self.lbl_file = tk.Label(root, text="No file selected", anchor="w", padx=10)
        self.lbl_file.pack(fill="x")

        # File list (visible in batch mode)
        list_frame = tk.Frame(root, padx=10, pady=5)
        list_frame.pack(fill="both", expand=False)
        self.listbox = tk.Listbox(list_frame, height=6)
        self.listbox.pack(fill="x")

        # Fields
        fields_frame = tk.LabelFrame(root, text="EXIF fields (leave blank to keep existing)", padx=10, pady=10)
        fields_frame.pack(fill="x", padx=10, pady=10)
        for i, (label, _flags, placeholder, _r) in enumerate(FIELDS):
            tk.Label(fields_frame, text=label, anchor="w", width=15).grid(row=i, column=0, sticky="w", pady=3)
            e = tk.Entry(fields_frame, width=35, fg="gray")
            e.insert(0, placeholder)
            def _clear(ev, ent=e, ph=placeholder):
                if ent.get() == ph:
                    ent.delete(0, tk.END)
                    ent.config(fg="black")
            def _restore(ev, ent=e, ph=placeholder):
                if not ent.get():
                    ent.insert(0, ph)
                    ent.config(fg="gray")
            e.bind("<FocusIn>", _clear)
            e.bind("<FocusOut>", _restore)
            e.grid(row=i, column=1, padx=5, pady=3)
            self.entries[label] = (e, placeholder)

        # Buttons
        btn = tk.Frame(root, padx=10, pady=10)
        btn.pack(fill="x")
        tk.Button(btn, text="Read EXIF (first file)", command=self.read_exif, width=22).pack(side="left", padx=5)
        tk.Button(btn, text="Write EXIF to All", command=self.write_exif, width=22).pack(side="right", padx=5)

        # Progress
        self.progress = ttk.Progressbar(root, mode="determinate")
        self.progress.pack(fill="x", padx=10, pady=5)

        # Status
        self.status = tk.Label(root, text="", fg="green", wraplength=540, justify="left")
        self.status.pack(padx=10, pady=5, fill="x")

        if not self.exiftool:
            self.status.config(
                text=("exiftool not found.\n"
                      "Place exiftool.exe in this folder:\n" + app_dir() +
                      "\n(If you downloaded the Windows zip, rename 'exiftool(-k).exe' to 'exiftool.exe'.)"),
                fg="red")
        else:
            self.status.config(text="exiftool: " + self.exiftool, fg="gray")

    # ---------- file pickers ----------
    FILETYPES = [
        ("All supported", "*.dng *.cr2 *.cr3 *.nef *.arw *.orf *.rw2 *.raf *.pef *.jpg *.jpeg *.tif *.tiff *.heic *.png"),
        ("All files", "*.*"),
    ]

    def set_files(self, paths):
        self.files = list(paths)
        self.listbox.delete(0, tk.END)
        for p in self.files:
            self.listbox.insert(tk.END, os.path.basename(p))
        if len(self.files) == 1:
            self.lbl_file.config(text=self.files[0])
        elif self.files:
            self.lbl_file.config(text=f"{len(self.files)} files selected (batch mode)")
        else:
            self.lbl_file.config(text="No file selected")

    def open_file(self):
        path = filedialog.askopenfilename(filetypes=self.FILETYPES)
        if path:
            self.set_files([path])
            self.read_exif()

    def open_files(self):
        paths = filedialog.askopenfilenames(filetypes=self.FILETYPES)
        if paths:
            self.set_files(paths)
            self.read_exif()

    def open_folder(self):
        d = filedialog.askdirectory()
        if not d:
            return
        exts = {".dng",".cr2",".cr3",".nef",".arw",".orf",".rw2",".raf",".pef",
                ".jpg",".jpeg",".tif",".tiff",".heic",".png"}
        paths = []
        for name in sorted(os.listdir(d)):
            full = os.path.join(d, name)
            if os.path.isfile(full) and os.path.splitext(name)[1].lower() in exts:
                paths.append(full)
        if not paths:
            messagebox.showinfo("No images", "No supported images found in folder.")
            return
        self.set_files(paths)
        self.read_exif()

    # ---------- exif ops ----------
    def read_exif(self):
        if not self.files or not self.exiftool:
            return
        try:
            result = subprocess.run(
                [self.exiftool, "-s", "-s", "-s", *READ_TAGS, self.files[0]],
                capture_output=True, text=True, timeout=15
            )
            lines = result.stdout.strip().split("\n")
            for i, (label, _f, _p, _r) in enumerate(FIELDS):
                entry, ph = self.entries[label]
                entry.delete(0, tk.END)
                if i < len(lines) and lines[i].strip():
                    entry.insert(0, lines[i].strip())
                    entry.config(fg="black")
                else:
                    entry.insert(0, ph)
                    entry.config(fg="gray")
            self.status.config(text=f"Read EXIF from {os.path.basename(self.files[0])}", fg="green")
        except Exception as ex:
            self.status.config(text=str(ex), fg="red")

    def write_exif(self):
        if not self.files:
            messagebox.showwarning("Warning", "Open file(s) first")
            return
        if not self.exiftool:
            messagebox.showerror("Error", "exiftool not found")
            return

        tag_args = []
        for (label, flags, placeholder, _r) in FIELDS:
            entry, ph = self.entries[label]
            val = entry.get().strip()
            if val and val != ph:
                for flag in flags:
                    tag_args.append(flag + val)
        if not tag_args:
            messagebox.showinfo("Nothing to write", "All fields are blank.")
            return

        # Single exiftool invocation handles many files efficiently.
        args = [self.exiftool, "-overwrite_original", *tag_args, *self.files]
        self.progress["maximum"] = len(self.files)
        self.progress["value"] = 0
        self.root.update_idletasks()
        try:
            result = subprocess.run(args, capture_output=True, text=True, timeout=600)
            self.progress["value"] = len(self.files)
            stdout = result.stdout.strip()
            stderr = result.stderr.strip()
            summary = stdout.splitlines()[-1] if stdout else "Done."
            if result.returncode == 0 and not stderr:
                self.status.config(text=f"Wrote EXIF to {len(self.files)} file(s). {summary}", fg="green")
                self.read_exif()
            elif result.returncode == 0 and stderr:
                # exiftool returns 0 even when it rejects some tags (e.g. non-numeric values)
                self.status.config(
                    text=f"Partial: {summary}\nWarnings: {stderr}",
                    fg="orange")
                self.read_exif()
            else:
                self.status.config(text="Error: " + (stderr or stdout), fg="red")
        except Exception as ex:
            self.status.config(text=str(ex), fg="red")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
