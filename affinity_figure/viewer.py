"""
viewer.py — contact sheet UI using customtkinter
"""

import customtkinter as ctk
from PIL import Image, ImageTk

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

THUMB_SIZE = 200
ZOOM_SIZE  = 800
FONT       = ("Segoe UI", 12)
FONT_SM    = ("Segoe UI", 10)


def _make_photo(path, size):
    img = Image.open(path).convert("RGB")
    ratio = min(size / img.width, size / img.height)
    new_w = max(1, int(img.width  * ratio))
    new_h = max(1, int(img.height * ratio))
    img = img.resize((new_w, new_h), Image.LANCZOS)
    out = Image.new("RGB", (size, size), (30, 30, 30))
    out.paste(img, ((size - new_w) // 2, (size - new_h) // 2))
    return ImageTk.PhotoImage(out)


class ContactSheetViewer:
    def __init__(self, groups, on_select):
        self.groups    = groups
        self.on_sel    = on_select
        self.selected  = None
        self.layer_idx = {n: 0 for n in groups}
        self.tcache    = {}
        self.zcache    = {}

        self.root = ctk.CTk()
        self.root.title("Select image → Open in Affinity")
        self.root.geometry("900x680")

        # ── zoom popup ────────────────────────────────────────
        self.zpop = ctk.CTkToplevel(self.root)
        self.zpop.overrideredirect(True)
        self.zpop.attributes("-topmost", True)
        self.zpop.attributes("-disabled", True)
        self.zpop.withdraw()
        self.zlbl = ctk.CTkLabel(self.zpop, text="")
        self.zlbl.pack(padx=2, pady=2)

        self._hover_name = None
        self._hover_job  = None

        self._build()
        self._poll_mouse()

    def _poll_mouse(self):
        if self.zpop.winfo_viewable():
            px = self.root.winfo_pointerx()
            py = self.root.winfo_pointery()
            rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
            rw, rh = self.root.winfo_width(), self.root.winfo_height()
            if not (rx <= px <= rx + rw and ry <= py <= ry + rh):
                self._hide_zoom()
        self.root.after(120, self._poll_mouse)

    def _build(self):
        ctk.CTkLabel(self.root,
                     text="Hover to zoom  ·  Click to cycle layers  ·  Select to open in Affinity",
                     font=FONT_SM, text_color="gray").pack(pady=(12, 4))

        # scrollable frame for thumbnails
        self.scroll = ctk.CTkScrollableFrame(self.root, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=12, pady=4)

        self.thumb_lbl  = {}
        self.layer_var  = {}
        COLS = 4

        for i, name in enumerate(sorted(self.groups)):
            paths   = self.groups[name]
            row, col = divmod(i, COLS)

            cell = ctk.CTkFrame(self.scroll, corner_radius=8)
            cell.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")

            key = f"{name}_0"
            self.tcache[key] = _make_photo(paths[0], THUMB_SIZE)

            # use a plain tk.Label for the image — CTkLabel handles images differently
            import tkinter as tk
            lbl = tk.Label(cell, image=self.tcache[key],
                           bg="#2b2b2b", cursor="hand2",
                           highlightthickness=2, highlightbackground="#2b2b2b")
            lbl.pack(padx=6, pady=6)
            lbl.bind("<Button-1>", lambda e, n=name: self._click(n))
            lbl.bind("<Enter>",    lambda e, n=name: self._enter(e, n))
            self.thumb_lbl[name] = lbl

            ctk.CTkLabel(cell, text=name, font=FONT,
                         wraplength=THUMB_SIZE).pack()

            var = ctk.StringVar(value=f"layer 1 / {len(paths)}")
            self.layer_var[name] = var
            ctk.CTkLabel(cell, textvariable=var, font=FONT_SM,
                         text_color="gray").pack(pady=(0, 6))

        # ── footer ────────────────────────────────────────────
        foot = ctk.CTkFrame(self.root, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=12)

        ctk.CTkButton(foot, text="Exit", width=100, fg_color="#444",
                      hover_color="#555",
                      command=self.root.destroy).pack(side="right", padx=4)

        self.open_btn = ctk.CTkButton(
            foot, text="Open in Affinity", width=160,
            state="disabled", command=self._confirm)
        self.open_btn.pack(side="right", padx=8)

    def _enter(self, event, name):
        self._hover_name = name
        if self._hover_job:
            self.root.after_cancel(self._hover_job)
        self._hover_job = self.root.after(350, lambda: self._show_zoom(name))

    def _show_zoom(self, name):
        if self._hover_name != name:
            return
        idx = self.layer_idx[name]
        key = f"{name}_{idx}"
        if key not in self.zcache:
            self.zcache[key] = _make_photo(self.groups[name][idx], ZOOM_SIZE)
        self.zlbl.configure(image=self.zcache[key])
        self.zlbl.image = self.zcache[key]

        rx = self.root.winfo_rootx()
        ry = self.root.winfo_rooty()
        rw = self.root.winfo_width()
        sw = self.root.winfo_screenwidth()
        zx = rx + rw + 8
        if zx + ZOOM_SIZE > sw:
            zx = rx - ZOOM_SIZE - 8
        self.zpop.geometry(f"+{zx}+{ry}")
        self.zpop.deiconify()

    def _hide_zoom(self):
        if self._hover_job:
            self.root.after_cancel(self._hover_job)
            self._hover_job = None
        self._hover_name = None
        self.zpop.withdraw()

    def _click(self, name):
        paths = self.groups[name]
        idx   = (self.layer_idx[name] + 1) % len(paths)
        self.layer_idx[name] = idx

        key = f"{name}_{idx}"
        if key not in self.tcache:
            self.tcache[key] = _make_photo(paths[idx], THUMB_SIZE)
        self.thumb_lbl[name].configure(image=self.tcache[key])
        self.layer_var[name].set(f"layer {idx + 1} / {len(paths)}")

        if self._hover_name == name and self.zpop.winfo_viewable():
            zkey = f"{name}_{idx}"
            if zkey not in self.zcache:
                self.zcache[zkey] = _make_photo(paths[idx], ZOOM_SIZE)
            self.zlbl.configure(image=self.zcache[zkey])
            self.zlbl.image = self.zcache[zkey]

        if self.selected and self.selected != name:
            self.thumb_lbl[self.selected].configure(highlightbackground="#2b2b2b")
        self.selected = name
        self.thumb_lbl[name].configure(highlightbackground="#1f6aa5")
        self.open_btn.configure(state="normal")

    def _confirm(self):
        if self.selected:
            paths = self.groups[self.selected]
            self.on_sel(self.selected, paths)

    def run(self):
        self.root.mainloop()


def show_contact_sheet(groups, on_select):
    ContactSheetViewer(groups, on_select).run()
