# -*- coding: utf-8 -*-
"""네이버 블로그 태그 자동 입력기 (macOS / Windows 공용)

AI가 추천한 태그를 붙여넣으면 분리해서, 블로그 태그 입력창에
하나씩 자동으로 붙여넣기 + 스페이스로 입력해 줍니다.
"""
import platform
import re
import sys
import threading
import time
import math
import queue
import tkinter as tk
from tkinter import ttk, messagebox

import pyautogui
import pyperclip

IS_MAC = platform.system() == "Darwin"
PASTE_KEY = "command" if IS_MAC else "ctrl"
FONT = "Apple SD Gothic Neo" if IS_MAC else "맑은 고딕"

# 마우스를 화면 왼쪽 위 모서리로 옮기면 비상 정지
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0

MAX_TAGS = 30
messages = queue.Queue()
running = False
closing = False
stop_event = threading.Event()


def accessibility_trusted(prompt=False):
    """맥 '손쉬운 사용' 권한 여부. prompt=True 면 권한 요청 창을 띄워 목록에 앱을 등록함.
    확인 불가 시 None 반환 (그 경우 막지 않고 진행)."""
    if not IS_MAC:
        return True
    try:
        import ctypes
        import ctypes.util
        app = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))
        cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
        app.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
        app.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
        if not prompt:
            return bool(app.AXIsProcessTrustedWithOptions(None))
        key = ctypes.c_void_p.in_dll(app, "kAXTrustedCheckOptionPrompt")
        true_val = ctypes.c_void_p.in_dll(cf, "kCFBooleanTrue")
        cf.CFDictionaryCreate.restype = ctypes.c_void_p
        cf.CFDictionaryCreate.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
        keys = (ctypes.c_void_p * 1)(key.value)
        vals = (ctypes.c_void_p * 1)(true_val.value)
        d = cf.CFDictionaryCreate(
            None, keys, vals, 1,
            ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryKeyCallBacks")),
            ctypes.addressof(ctypes.c_char.in_dll(cf, "kCFTypeDictionaryValueCallBacks")))
        return bool(app.AXIsProcessTrustedWithOptions(d))
    except Exception:
        return None


PERMISSION_HELP = (
    "이 앱에 '손쉬운 사용' 권한이 없어서 자동 입력을 할 수 없습니다.\n\n"
    "1) 방금 뜬 창에서 '시스템 설정 열기' 클릭\n"
    "2) 목록에서 이 앱의 스위치를 켜기\n"
    "3) 이 앱을 완전히 종료(⌘+Q)한 뒤 다시 실행")


def split_tags(raw):
    tags = re.split(r"[#＃,，;；\s]+", raw.strip())
    return list(dict.fromkeys(t for t in tags if t))


def get_tags():
    return split_tags(input_text.get("1.0", "end"))


def preview(event=None):
    tags = get_tags()
    preview_text.config(state="normal")
    preview_text.delete("1.0", "end")
    preview_text.insert("1.0", " ".join("#" + t for t in tags[:MAX_TAGS]))
    preview_text.config(state="disabled")
    extra = max(0, len(tags) - MAX_TAGS)
    count_label.config(text=f"입력 예정: {min(len(tags), MAX_TAGS)}/30개" +
                       (f"  |  초과 {extra}개 제외" if extra else ""),
                       foreground="#b45309" if extra else "#166534")


def _clipboard_text():
    try:
        text = pyperclip.paste()
    except Exception:
        text = ""
    if not text:
        try:
            text = root.clipboard_get()
        except tk.TclError:
            text = ""
    return text or ""


def paste_tags():
    text = _clipboard_text()
    if not text.strip():
        status_label.config(text="클립보드가 비어 있습니다. 먼저 태그를 복사(⌘+C)하세요.")
        return
    input_text.delete("1.0", "end")
    input_text.insert("1.0", text)
    preview()
    status_label.config(text=f"불러오기 완료: {len(text)}글자")


def clear_tags():
    input_text.delete("1.0", "end")
    preview()


def set_status(text):
    messages.put(("status", text))


def stop_input():
    stop_event.set()


def emergency_stop():
    if stop_event.is_set():
        return True
    try:
        x, y = pyautogui.position()
        if (x, y) in pyautogui.FAILSAFE_POINTS:
            return True
        if IS_MAC:
            from Quartz import CGEventSourceKeyState, kCGEventSourceStateCombinedSessionState
            if CGEventSourceKeyState(kCGEventSourceStateCombinedSessionState, 53):
                return True
        elif platform.system() == "Windows":
            import ctypes
            if ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
                return True
    except Exception:
        pass
    return False


def wait_or_stop(seconds):
    deadline = time.monotonic() + seconds
    while True:
        if emergency_stop():
            stop_event.set()
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        stop_event.wait(min(0.05, remaining))


def auto_input(tags, delay, interval):
    original_clipboard = None
    last_written = None
    completed = 0
    try:
        original_clipboard = pyperclip.paste()
        for sec in range(delay, 0, -1):
            set_status(f"{sec}초 후 시작 — 블로그 태그 입력칸을 클릭하세요.")
            if wait_or_stop(1):
                return
        for index, tag in enumerate(tags, start=1):
            if emergency_stop():
                stop_event.set()
                return
            set_status(f"입력 중: {index}/{len(tags)} — {tag}")
            pyperclip.copy(tag)
            last_written = tag
            if wait_or_stop(0.06):
                return
            pyautogui.hotkey(PASTE_KEY, "v")
            if wait_or_stop(0.2):
                return
            pyautogui.press("space")
            completed = index
            messages.put(("progress", completed))
            if wait_or_stop(interval):
                return
        set_status(f"자동 입력 완료: {completed}개 전송")
    except pyautogui.FailSafeException:
        stop_event.set()
    except Exception as e:
        set_status(f"오류: {e}")
    finally:
        if stop_event.is_set():
            set_status(f"중단됨: {completed}개 전송")
        try:
            if original_clipboard is not None and last_written is not None and pyperclip.paste() == last_written:
                pyperclip.copy(original_clipboard)
        except Exception:
            pass
        messages.put(("done", None))


def process_messages():
    global running
    try:
        while True:
            kind, value = messages.get_nowait()
            if kind == "status":
                status_label.config(text=value)
            elif kind == "progress":
                progress["value"] = value
            elif kind == "done":
                running = False
                start_button.config(state="normal")
                stop_button.config(state="disabled")
                if closing:
                    root.destroy()
                    return
    except queue.Empty:
        pass
    root.after(50, process_messages)


def start_input():
    global running
    if running:
        return
    tags = get_tags()
    if not tags:
        paste_tags()
        tags = get_tags()
    if not tags:
        messagebox.showwarning("알림", "먼저 태그를 복사하거나 입력하세요.")
        return
    if len(tags) > MAX_TAGS:
        if not messagebox.askokcancel("30개 제한", f"처음 {MAX_TAGS}개만 입력합니다. 나머지 {len(tags)-MAX_TAGS}개는 제외합니다."):
            return
    tags = tags[:MAX_TAGS]
    try:
        delay = int(delay_var.get())
        interval = float(interval_var.get())
        if not 1 <= delay <= 60 or not math.isfinite(interval) or not 0.1 <= interval <= 10:
            raise ValueError
    except ValueError:
        messagebox.showwarning("알림", "대기 1~60초, 간격 0.1~10초로 설정하세요.")
        return
    if accessibility_trusted(prompt=False) is False:
        accessibility_trusted(prompt=True)
        messagebox.showwarning("권한 필요", PERMISSION_HELP)
        return
    stop_event.clear()
    running = True
    progress.config(maximum=len(tags), value=0)
    start_button.config(state="disabled")
    stop_button.config(state="normal")
    threading.Thread(target=auto_input, args=(tags, delay, interval), daemon=False).start()


def close_program():
    global closing
    if running:
        closing = True
        stop_event.set()
        status_label.config(text="안전하게 종료하는 중...")
    else:
        root.destroy()


# ---------------- UI ----------------
root = tk.Tk()
root.title("네이버 블로그 태그 자동 입력기 v7 개선판")
root.geometry("650x650")
root.minsize(580, 620)

main = ttk.Frame(root, padding=15)
main.pack(fill="both", expand=True)

tk.Label(main, text="네이버 블로그 태그 자동 입력기", font=(FONT, 18, "bold")).pack(pady=(0, 10))
tk.Label(main, text="태그를 붙여넣거나 클립보드 불러오기를 누르세요.").pack(anchor="w")

input_text = tk.Text(main, height=6, font=(FONT, 12), wrap="word")
input_text.pack(fill="both", expand=True, pady=5)
input_text.bind("<KeyRelease>", preview)


def _paste(event=None):
    text = _clipboard_text()
    if not text:
        status_label.config(text="클립보드가 비어 있습니다. 먼저 태그를 복사(⌘+C)하세요.")
        return "break"
    try:
        input_text.delete("sel.first", "sel.last")
    except tk.TclError:
        pass
    input_text.insert("insert", text)
    preview()
    status_label.config(text=f"붙여넣기 완료: {len(text)}글자")
    return "break"


def _copy(event=None):
    try:
        pyperclip.copy(input_text.get("sel.first", "sel.last"))
    except tk.TclError:
        pass
    return "break"


def _cut(event=None):
    _copy()
    try:
        input_text.delete("sel.first", "sel.last")
    except tk.TclError:
        pass
    preview()
    return "break"


def _select_all(event=None):
    input_text.tag_add("sel", "1.0", "end-1c")
    return "break"


# 입력 언어가 한글이어도 단축키가 동작하도록 글자·키코드로 직접 판별
_CHAR_ACTIONS = {
    "v": _paste, "V": _paste, "ㅍ": _paste,
    "c": _copy, "C": _copy, "ㅊ": _copy,
    "x": _cut, "X": _cut, "ㅌ": _cut,
    "a": _select_all, "A": _select_all, "ㅁ": _select_all,
}
_MAC_KEYCODE_ACTIONS = {9: _paste, 8: _copy, 7: _cut, 0: _select_all}


def _on_key(event):
    # Command(0x8) 또는 Control(0x4) 이 눌린 경우만
    if not (event.state & 0x8 or event.state & 0x4):
        return None
    action = _CHAR_ACTIONS.get(event.char) or _CHAR_ACTIONS.get(event.keysym)
    if action is None and IS_MAC and event.keycode > 0xFFFF:
        action = _MAC_KEYCODE_ACTIONS.get(event.keycode >> 16)
    if action is not None:
        return action(event)
    return None


input_text.bind("<Key>", _on_key)

buttons = ttk.Frame(main)
buttons.pack(fill="x", pady=5)
ttk.Button(buttons, text="클립보드 불러오기", command=paste_tags).pack(side="left", padx=3)
ttk.Button(buttons, text="초기화", command=clear_tags).pack(side="right", padx=3)

count_label = tk.Label(main, text="총 0개 태그")
count_label.pack(anchor="w", pady=4)
preview_text = tk.Text(main, height=6, font=(FONT, 11), bg="#eeeeee", wrap="word", state="disabled")
preview_text.pack(fill="x")

settings = ttk.LabelFrame(main, text="입력 설정", padding=10)
settings.pack(fill="x", pady=10)
delay_var = tk.StringVar(value="3")
interval_var = tk.StringVar(value="0.5")
ttk.Label(settings, text="시작 대기(초)").pack(side="left")
ttk.Entry(settings, textvariable=delay_var, width=5).pack(side="left", padx=(5, 15))
ttk.Label(settings, text="태그 입력 간격(초)").pack(side="left")
ttk.Entry(settings, textvariable=interval_var, width=5).pack(side="left", padx=5)

control = ttk.Frame(main)
control.pack(fill="x", pady=5)
start_button = ttk.Button(control, text="자동 입력 시작", command=start_input)
start_button.pack(side="left", fill="x", expand=True, padx=3)
stop_button = ttk.Button(control, text="중단", command=stop_input, state="disabled")
stop_button.pack(side="left", fill="x", expand=True, padx=3)
progress = ttk.Progressbar(main, mode="determinate", maximum=30)
progress.pack(fill="x", pady=4)

status_label = tk.Label(main, text="입력 대기 중", font=(FONT, 11, "bold"))
status_label.pack(pady=(8, 0))
tk.Label(main, text="시작 버튼을 누른 뒤 블로그 태그 입력창을 클릭하세요.\n"
                    "비상 정지: 마우스를 화면 왼쪽 위 모서리로 이동 (ESC도 지원)",
         foreground="gray").pack()

root.bind_all("<Escape>", lambda e: stop_event.set())


def _grab_focus():
    """터미널에서 실행해도 이 창이 키보드 입력을 받도록 앞으로 가져옴"""
    try:
        root.lift()
        root.attributes("-topmost", True)
        root.after(400, lambda: root.attributes("-topmost", False))
        root.focus_force()
        input_text.focus_set()
        if IS_MAC and not getattr(sys, "frozen", False):
            import os
            import subprocess
            subprocess.Popen(
                ["osascript", "-e",
                 'tell application "System Events" to set frontmost of '
                 f'(first process whose unix id is {os.getpid()}) to true'],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


root.after(300, _grab_focus)


def _startup_permission_check():
    if accessibility_trusted(prompt=True) is False:
        status_label.config(text="⚠ 손쉬운 사용 권한이 필요합니다 (시스템 설정에서 켜기)")


root.after(800, _startup_permission_check)
root.after(50, process_messages)

root.protocol("WM_DELETE_WINDOW", close_program)
root.mainloop()
