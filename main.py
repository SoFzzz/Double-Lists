from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import tkinter as tk
from tkinter import filedialog


try:
    import vlc
except Exception as e:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: python-vlc.\n\n"
        "Install it with:\n"
        "  python -m pip install python-vlc\n"
    ) from e


@dataclass
class PlaybackNode:
    value: Dict[str, Any]
    prev: Optional["PlaybackNode"] = None
    next: Optional["PlaybackNode"] = None


class PlaybackQueue:
    def __init__(self) -> None:
        self._head: Optional[PlaybackNode] = None
        self._tail: Optional[PlaybackNode] = None
        self._current: Optional[PlaybackNode] = None

    def clear(self) -> None:
        self._head = None
        self._tail = None
        self._current = None

    def add(self, path: str) -> Dict[str, Any]:
        item = _make_item(path)
        node = PlaybackNode(item)

        if self._tail is None:
            self._head = node
            self._tail = node
            self._current = node
            return item

        node.prev = self._tail
        self._tail.next = node
        self._tail = node
        self._current = node
        return item

    def current(self) -> Optional[Dict[str, Any]]:
        if self._current is None:
            return None
        return self._current.value

    def next(self) -> Optional[Dict[str, Any]]:
        if self._current is None or self._current.next is None:
            return None
        self._current = self._current.next
        return self._current.value

    def previous(self) -> Optional[Dict[str, Any]]:
        if self._current is None or self._current.prev is None:
            return None
        self._current = self._current.prev
        return self._current.value


def _make_item(path: str) -> Dict[str, Any]:
    p = Path(path).resolve()
    return {
        "path": str(p),
        "title": p.name,
    }


class GroTerApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("GroTer")
        self.root.geometry("1100x720")
        self.root.minsize(900, 600)

        self.queue = PlaybackQueue()
        self._seeking = False
        self._last_state = None

        try:
            self.vlc_instance = vlc.Instance()
            self.player = self.vlc_instance.media_player_new()
        except Exception as e:
            raise SystemExit(
                "python-vlc is installed but VLC runtime is missing.\n"
                "Install VLC media player and retry."
            ) from e

        self._build_ui()
        self.root.update_idletasks()
        self.player.set_hwnd(self.video_frame.winfo_id())
        self.player.audio_set_volume(90)

        self.root.after(250, self._poll)

    def _build_ui(self) -> None:
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=0)
        self.root.grid_columnconfigure(0, weight=1)

        self.video_frame = tk.Frame(self.root, bg="black", height=460)
        self.video_frame.grid(row=0, column=0, sticky="nsew")

        controls = tk.Frame(self.root, padx=12, pady=10)
        controls.grid(row=1, column=0, sticky="ew")
        controls.grid_columnconfigure(0, weight=1)

        self.filename_var = tk.StringVar(value="No file loaded")
        file_label = tk.Label(controls, textvariable=self.filename_var, anchor="w")
        file_label.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        row1 = tk.Frame(controls)
        row1.grid(row=1, column=0, sticky="ew")

        tk.Button(row1, text="Open", width=10, command=self.open_file).pack(
            side="left", padx=(0, 6)
        )
        tk.Button(row1, text="Previous", width=10, command=self.play_previous).pack(
            side="left", padx=6
        )
        self.play_btn = tk.Button(
            row1, text="Play", width=10, command=self.toggle_play_pause
        )
        self.play_btn.pack(side="left", padx=6)
        tk.Button(row1, text="Stop", width=10, command=self.stop).pack(
            side="left", padx=6
        )
        tk.Button(row1, text="Next", width=10, command=self.play_next).pack(
            side="left", padx=6
        )

        vol_wrap = tk.Frame(row1)
        vol_wrap.pack(side="right")
        tk.Label(vol_wrap, text="Volume").pack(side="left", padx=(0, 6))
        self.volume_scale = tk.Scale(
            vol_wrap,
            from_=0,
            to=100,
            orient="horizontal",
            length=170,
            showvalue=True,
            command=self.on_volume,
        )
        self.volume_scale.set(90)
        self.volume_scale.pack(side="left")

        row2 = tk.Frame(controls)
        row2.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        row2.grid_columnconfigure(1, weight=1)

        self.time_now_var = tk.StringVar(value="0:00")
        self.time_total_var = tk.StringVar(value="0:00")

        tk.Label(row2, textvariable=self.time_now_var, width=6, anchor="w").grid(
            row=0, column=0, sticky="w"
        )

        self.seek_scale = tk.Scale(
            row2,
            from_=0,
            to=1000,
            orient="horizontal",
            showvalue=False,
            command=self.on_seek_drag,
        )
        self.seek_scale.grid(row=0, column=1, sticky="ew", padx=6)
        self.seek_scale.bind("<ButtonPress-1>", self.on_seek_start)
        self.seek_scale.bind("<ButtonRelease-1>", self.on_seek_end)

        tk.Label(row2, textvariable=self.time_total_var, width=6, anchor="e").grid(
            row=0, column=2, sticky="e"
        )

    def open_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Open video",
            filetypes=[
                (
                    "Video files",
                    "*.mp4 *.mkv *.webm *.avi *.mov *.m4v *.wmv",
                ),
                ("All files", "*.*"),
            ],
        )
        if not path:
            return

        item = self.queue.add(path)
        self._play_item(item)

    def _play_item(self, item: Dict[str, Any]) -> None:
        media = self.vlc_instance.media_new(item["path"])
        self.player.set_media(media)
        self.player.play()
        self.filename_var.set(item.get("title", item["path"]))
        self.play_btn.configure(text="Pause")

    def toggle_play_pause(self) -> None:
        current = self.queue.current()
        if current is None:
            return

        if self.player.is_playing():
            self.player.pause()
            self.play_btn.configure(text="Play")
        else:
            self.player.play()
            self.play_btn.configure(text="Pause")

    def stop(self) -> None:
        self.player.stop()
        self.seek_scale.set(0)
        self.time_now_var.set("0:00")
        self.play_btn.configure(text="Play")

    def play_next(self) -> None:
        item = self.queue.next()
        if item is not None:
            self._play_item(item)

    def play_previous(self) -> None:
        item = self.queue.previous()
        if item is not None:
            self._play_item(item)

    def on_volume(self, value: str) -> None:
        self.player.audio_set_volume(int(float(value)))

    def on_seek_start(self, _event) -> None:
        self._seeking = True

    def on_seek_drag(self, _value: str) -> None:
        if not self._seeking:
            return

    def on_seek_end(self, _event) -> None:
        self._seeking = False
        length = self.player.get_length()
        if length <= 0:
            return
        ratio = self.seek_scale.get() / 1000.0
        target = int(length * ratio)
        self.player.set_time(target)

    def _poll(self) -> None:
        length = self.player.get_length()
        pos = self.player.get_time()

        if length and length > 0:
            self.time_total_var.set(_fmt_ms(length))
        else:
            self.time_total_var.set("0:00")

        if pos and pos >= 0:
            self.time_now_var.set(_fmt_ms(pos))
        else:
            self.time_now_var.set("0:00")

        if not self._seeking and length and length > 0 and pos >= 0:
            ratio = max(0.0, min(1.0, pos / length))
            self.seek_scale.set(int(ratio * 1000))

        state = self.player.get_state()
        if state == vlc.State.Ended and self._last_state != vlc.State.Ended:
            nxt = self.queue.next()
            if nxt is not None:
                self._play_item(nxt)
            else:
                self.play_btn.configure(text="Play")

        self._last_state = state
        self.root.after(250, self._poll)

    def run(self) -> None:
        self.root.mainloop()


def _fmt_ms(ms: int) -> str:
    total = int(max(0, ms) / 1000)
    minutes = total // 60
    seconds = total % 60
    return f"{minutes}:{seconds:02d}"


if __name__ == "__main__":
    GroTerApp().run()
