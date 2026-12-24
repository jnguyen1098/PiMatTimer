"""Touchscreen timer. Run with 'keyboard' for a window with no GPIO or LAN service."""

import socket
import sys
import tkinter as tk
from contextlib import ExitStack
from subprocess import call
from time import monotonic_ns

from PIL import ImageTk

from imagegen import render
from practice import BASE, data_home
from releases import exclusive
from results import format_time
from storage import Library
from timing import KeyboardEvents, PadEvents
from webserver import server

FRAME_NS = 10_000_000


def open_session(keyboard, *, live=True):
    library = Library(data_home(), "desktop" if keyboard else "wired")
    old = None
    if not keyboard and ((BASE / "resources/settings.txt").exists() or (BASE / "solves").is_dir()):
        old = BASE
    library.ensure(old)
    return library.session(live=live)


class Stopwatch:
    panel = None
    _closed = False

    def __init__(self, keyboard=False, session=None):
        self.keyboard = keyboard
        self.root = tk.Tk()
        self.root.title("PiMatTimer")
        self.root.geometry("480x320+0+0")
        self.root.config(bg="#BFBFBF")
        if not keyboard:
            self.root.attributes("-fullscreen", True)
            self.root.config(cursor="none")
        else:
            self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.exit)
        self.session = session or open_session(keyboard)
        self.resources = str(BASE / "resources") + "/"
        self.on_timer = True
        self._pending_menu = None
        self.next_paint = 0
        self.inspection_value = None
        self.last_result = "0.00"
        self.ipLabel = tk.Label(self.root, bg="#BFBFBF", text="No internet connection",
                                font=("Arial", 12))
        if keyboard:
            self.events = KeyboardEvents()
            self._bind_keyboard()
        else:
            from gpiozero import Button

            self.events = PadEvents([Button(19), Button(26)])
            self.connect_webserver(True)

        # timer label
        self.display = tk.Label(self.root, bg="#BFBFBF", text="0.00", font=("Arial Bold", 50))
        self.display.place(relx=0.5, rely=0.48, anchor="center")

        # settings button
        self.settingImage = tk.PhotoImage(file=self.resources + "settingsicon.gif")

        self.settingsButton = tk.Button(
            self.root,
            highlightthickness=0,
            text="Back",
            image=self.settingImage,
            font=("Arial 12 bold"),
            command=self.view_settings,
        )
        self.settingsButton.place(relx=0.09, rely=0.92, anchor="center")

        # logo label
        self.logoImage = tk.PhotoImage(file=self.resources + "logo.gif")
        self.logo = tk.Label(self.root, bg="#BFBFBF", image=self.logoImage)

        # divider label
        self.barImage = tk.PhotoImage(file=self.resources + "bar.gif")
        self.bar = tk.Label(self.root, bg="#BFBFBF", image=self.barImage)

        # cube dropdown
        self.cubeList = ["3x3x3", "2x2x2", "4x4x4", "5x5x5", "6x6x6", "7x7x7"]
        self.selectedCube = tk.StringVar(self.root)
        self.selectedCube.set(self.session.puzzle)

        self.dropdownLabel = tk.Label(
            self.root, bg="#BFBFBF", font=("Arial 13 bold"), text="Select puzzle type"
        )

        self.cubeDropdown = tk.OptionMenu(self.root, self.selectedCube, *self.cubeList)

        # inspection dropdown
        self.inspectionList = ["No ", "Yes"]
        self.selectedInspection = tk.StringVar(self.root)
        self.selectedInspection.set("Yes" if self.session.inspection else "No")

        self.inspectionLabel = tk.Label(
            self.root, bg="#BFBFBF", font=("Arial 13 bold"), text="Use WCA Inspection"
        )

        self.inspectionDropdown = tk.OptionMenu(
            self.root, self.selectedInspection, *self.inspectionList
        )

        # listbox and scrollbar
        self.scrollbar = tk.Scrollbar(self.root)
        self.solvesList = tk.Listbox(
            self.root,
            height=14,
            width=58,
            yscrollcommand=self.scrollbar.set,
            font=("Arial 11 bold"),
        )
        self.scrollbar.config(command=self.solvesList.yview)

        # ao5 label
        self.ao5Label = tk.Label(self.root, bg="#BFBFBF", text="ao5: ", font=("Arial 13 bold"))
        self.ao5Label.place(relx=0.5, rely=0.64, anchor="center")

        # ao12 label
        self.ao12Label = tk.Label(self.root, bg="#BFBFBF", text="ao12: ", font=("Arial 13 bold"))
        self.ao12Label.place(relx=0.5, rely=0.72, anchor="center")

        # view solves button
        self.infoImage = tk.PhotoImage(file=self.resources + "infoicon.gif")
        self.infoButton = tk.Button(
            self.root, image=self.infoImage, highlightthickness=0, command=self.view_solves
        )
        self.infoButton.place(relx=0.195, rely=0.92, anchor="center")

        # view records button
        self.recordImage = tk.PhotoImage(file=self.resources + "recordicon.gif")
        self.recordButton = tk.Button(
            self.root, image=self.recordImage, highlightthickness=0, command=self.view_records
        )
        self.recordButton.place(relx=0.3, rely=0.92, anchor="center")

        # pb image label
        self.pbIcon = tk.PhotoImage(file=self.resources + "pb.gif")
        self.pbImage = tk.Label(self.root, bg="#BFBFBF", image=self.pbIcon)

        # record title label
        self.recordTitle = tk.Label(
            self.root, bg="#BFBFBF", text="3x3x3 Personal Bests", font=("Arial 18 bold")
        )

        # pb record label
        self.singleRecord = tk.Label(
            self.root, bg="#BFBFBF", text="Single: ", font=("Arial 15 bold")
        )

        # ao5 record label
        self.ao5Record = tk.Label(self.root, bg="#BFBFBF", text="ao5: ", font=("Arial 15 bold"))

        # ao12 title label
        self.ao12Record = tk.Label(self.root, bg="#BFBFBF", text="ao12: ", font=("Arial 15 bold"))

        # back button
        self.backButton = tk.Button(
            self.root, text="Back", font=("Arial 12 bold"), command=self.view_timer
        )

        # delete selected button
        self.removeSelected = tk.Button(
            self.root,
            text="Delete Selected Time",
            font=("Arial 12 bold"),
            command=self.remove_selected,
        )

        # exit button
        self.exitButton = tk.Button(self.root, text="Exit", font=("Arial 12 bold"), command=self.exit)

        # sleep button
        self.sleepButton = tk.Button(
            self.root, text="Sleep", font=("Arial 12 bold"), command=self.sleep_display
        )

        # shutdown button
        self.shutdownButton = tk.Button(
            self.root, text="Shutdown", font=("Arial 12 bold"), fg="#F80000", command=self.shutdown
        )

        self.scramble = tk.Label(self.root, bg="#BFBFBF")
        self.scrambleImage = tk.Label(self.root, bg="#BFBFBF")
        self.show_scramble()
        self.update_averages()
        self.check_input()

    def _bind_keyboard(self):
        waiting = {}

        def press(event):
            key = event.keysym.lower()
            if key == "escape":
                self.cancel()
            if key in waiting:  # X11 can emit a synthetic release/press pair on repeat.
                self.root.after_cancel(waiting.pop(key))
            if self.on_timer:
                self.events.press(key)

        def release(event):
            key = event.keysym.lower()
            if key not in self.events.held or key in waiting:
                return
            stamp = monotonic_ns()

            def finish():
                waiting.pop(key, None)
                self.events.release(key, stamp)

            waiting[key] = self.root.after_idle(finish)

        self.root.bind("<KeyPress>", press)
        self.root.bind("<KeyRelease>", release)
        self.root.bind("<FocusOut>", lambda event: self.cancel() if event.widget == self.root else None)

    def cancel(self):
        if self.keyboard and self.on_timer:
            self.events.clear()
            self.session.cancel()
            self.display.config(text=self.last_result, foreground="black")
            self.view_timer()

    def connect_webserver(self, retry):
        if getattr(self, "export_thread", None) and self.export_thread.is_alive():
            return
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("8.8.8.8", 8080))
                address = sock.getsockname()[0]
            self.export_thread = server.start(address, self.session.solves)
            self.ipLabel.config(text=f"Visit http://{address}:8080\non your PC to export your solves")
        except (OSError, SystemExit):
            self.ipLabel.config(text="No internet connection")
            if retry:
                self._retry = self.root.after(3000, self.connect_webserver, False)

    def _painted(self):
        if self.panel is not None:
            # Tk can still have buffered X requests in its idle drawing pass.
            # Wake on the next timer turn, once X has had a chance to paint.
            self.root.after_idle(self.root.after, 1, self.panel.notify)

    def check_input(self):
        try:
            for pad, pressed, timestamp in self.events.drain():
                if not self.on_timer:
                    continue
                prior = self.session.timer.state
                self.session.edge(pad, pressed, timestamp)
                if prior != self.session.timer.state:
                    self.refresh()
            if self.session.saving:
                self._check_saves()
            now = monotonic_ns()
            timer = self.session.timer
            prior = timer.state
            timer.advance(now)
            if prior != timer.state:
                self.refresh()
            if timer.state == "running" and now >= self.next_paint:
                value = format_time(timer.elapsed(now))
                self.display.config(text=value)
                self._painted()
                # Wake on the next frame boundary instead of waiting a full extra input poll.
                self.next_paint = now + FRAME_NS
            elif timer.state in ("inspection", "ready"):
                seconds = (timer.deadline - now - 1) // 1_000_000_000
                if seconds != self.inspection_value:
                    self.display.config(text=str(seconds))
                    self.inspection_value = seconds
                    self._painted()
        finally:
            delay = 8
            if self.session.timer.state == "running":
                delay = min(8, max(1, (self.next_paint - monotonic_ns() + 999_999) // 1_000_000))
            self._tick = self.root.after(delay, self.check_input)

    def _check_saves(self):
        moves = self.session.scramble
        if not self.session.poll_saves():
            return
        self.update_averages()
        if moves != self.session.scramble:
            self.show_scramble()
        if self._pending_menu:
            action, self._pending_menu = self._pending_menu, None
            self.on_timer = True
            action()

    def refresh(self):
        timer = self.session.timer
        if timer.state == "armed":
            self.hide_timer()
            self.display.config(foreground="green")
        elif timer.state == "inspection":
            self.inspection_value = None
            self.display.config(foreground="red")
        elif timer.state == "ready":
            self.display.config(foreground="green")
        elif timer.state == "running":
            self.next_paint = 0
            self.display.config(foreground="black")
        elif timer.state == "stopped":
            self.last_result = format_time(timer.result)
            self.display.config(text=self.last_result, foreground="red")
            self.show_scramble()
            self.view_timer()
        elif timer.state == "idle":
            self.display.config(foreground="black")
        self._painted()

    def hide_timer(self):
        for widget in (self.ao5Label, self.ao12Label, self.scramble, self.infoButton,
                       self.settingsButton, self.scrambleImage, self.recordButton):
            widget.place_forget()

    def open_menu(self, action):
        if not self.on_timer or not self.session.idle:
            return False
        self.on_timer = False
        if self.session.saving:
            # Honour the tap once the writer gives back the history. Don't block Tk
            # or let a delete, puzzle switch or power command overtake an append.
            self._pending_menu = action
            return False
        self.hide_timer()
        self.display.place_forget()
        return True

    def view_solves(self):
        if not self.open_menu(self.view_solves):
            return
        self.solvesList.pack(side=tk.LEFT, anchor=tk.NW, fill=tk.X)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.BOTH)
        self.backButton.place(relx=0.2, rely=0.92, anchor="center")
        self.removeSelected.place(relx=0.65, rely=0.92, anchor="center")
        self.fill_solves()

    def fill_solves(self):
        self.solvesList.delete(0, tk.END)
        self.solve_rows = {}
        entries = self.session.history.entries
        for number in range(len(entries), 0, -1):
            entry = entries[number - 1]
            self.solve_rows[self.solvesList.size()] = number - 1
            padding = "  " if number < 10 else ""
            self.solvesList.insert(tk.END, f"{padding}{number}) {format_time(entry.value)}")
            scramble = entry.scramble
            if len(scramble) > 70:
                scramble = self.split_scramble(scramble, len(scramble) // 40)
            for row in scramble.split("\n"):
                self.solvesList.insert(tk.END, row)
            self.solvesList.insert(tk.END, " ")

    def remove_selected(self):
        selection = self.solvesList.curselection()
        if not selection or selection[0] not in self.solve_rows:
            return
        history = self.session.history
        try:
            history.remove(self.solve_rows[selection[0]])
        except ValueError:
            history.load()
        self.update_averages()
        self.fill_solves()
        if self.solvesList.size():
            self.solvesList.see(min(selection[0], self.solvesList.size() - 1))

    def view_timer(self):
        if self.logo.winfo_ismapped():
            self.session.configure(self.selectedCube.get(), self.selectedInspection.get() == "Yes")
            self.show_scramble()
            self.update_averages()
            if not self.keyboard and self.ipLabel["text"] == "No internet connection":
                self.connect_webserver(False)
        self.on_timer = True
        self.display.place(relx=0.5, rely=0.48, anchor="center")

        self.infoButton.place(relx=0.195, rely=0.92, anchor="center")
        self.recordButton.place(relx=0.3, rely=0.92, anchor="center")
        self.ao5Label.place(relx=0.5, rely=0.64, anchor="center")
        self.ao12Label.place(relx=0.5, rely=0.72, anchor="center")
        self.settingsButton.place(relx=0.09, rely=0.92, anchor="center")

        self.place_scramble()
        self.display.lift()
        self.backButton.place_forget()
        self.solvesList.pack_forget()
        self.scrollbar.pack_forget()
        self.removeSelected.place_forget()
        self.exitButton.place_forget()
        self.shutdownButton.place_forget()
        self.cubeDropdown.place_forget()
        self.logo.place_forget()
        self.dropdownLabel.place_forget()
        self.ipLabel.place_forget()
        self.inspectionDropdown.place_forget()
        self.inspectionLabel.place_forget()
        self.bar.place_forget()
        self.sleepButton.place_forget()
        self.pbImage.place_forget()
        self.recordTitle.place_forget()
        self.singleRecord.place_forget()
        self.ao5Record.place_forget()
        self.ao12Record.place_forget()

    def view_settings(self):
        if not self.open_menu(self.view_settings):
            return
        self.exitButton.place(relx=0.28, rely=0.92, anchor="center")
        self.sleepButton.place(relx=0.45, rely=0.92, anchor="center")
        self.shutdownButton.place(relx=0.85, rely=0.92, anchor="center")
        self.backButton.place(relx=0.11, rely=0.92, anchor="center")
        self.cubeDropdown.place(relx=0.69, rely=0.18, anchor="center")
        self.logo.place(relx=0.28, rely=0.5, anchor="center")
        self.dropdownLabel.place(relx=0.76, rely=0.045, anchor="center")
        self.ipLabel.place(relx=0.28, rely=0.08, anchor="center")
        self.inspectionDropdown.place(relx=0.67, rely=0.48, anchor="center")
        self.inspectionLabel.place(relx=0.78, rely=0.345, anchor="center")
        self.bar.place(relx=0, rely=0.82, anchor=tk.W)

    def view_records(self):
        if not self.open_menu(self.view_records):
            return
        self.backButton.place(relx=0.5, rely=0.92, anchor="center")
        self.pbImage.place(anchor=tk.NW)
        self.recordTitle.config(text=self.selectedCube.get() + " Personal Bests")
        self.recordTitle.place(relx=0.5, rely=0.1, anchor="center")
        for label, title, size in [
            (self.singleRecord, "Single", 1),
            (self.ao5Record, "ao5", 5),
            (self.ao12Record, "ao12", 12),
        ]:
            value = format_time(self.session.history.records[size])
            label.config(text=f"{title}: {value}")

        self.singleRecord.place(relx=0.5, rely=0.3, anchor="center")
        self.ao5Record.place(relx=0.5, rely=0.5, anchor="center")
        self.ao12Record.place(relx=0.5, rely=0.7, anchor="center")

    def update_averages(self):
        for size, label in ((5, self.ao5Label), (12, self.ao12Label)):
            label.config(text=f"ao{size}: {format_time(self.session.history.average(size))}")

    def show_scramble(self):
        puzzle = self.session.puzzle
        rows, size = {2: (1, 15), 3: (2, 15), 4: (3, 14), 5: (4, 12), 6: (6, 10), 7: (7, 10)}[
            int(puzzle[0])
        ]
        text = self.split_scramble(self.session.scramble + "\n", rows)
        self.scramble.config(text=text, font=("Arial", size, "bold"))
        if puzzle == "3x3x3":
            self.scramblePic = ImageTk.PhotoImage(render(self.session.scramble))
            self.scrambleImage.config(image=self.scramblePic)

        self.place_scramble()
        self.display.lift()

    def place_scramble(self):
        size = int(self.selectedCube.get()[0])
        y = 0.13 if size <= 3 else 0.16 if size <= 5 else 0.2
        self.scramble.place(relx=0.5, rely=y, anchor="center")
        if size == 3:
            self.scrambleImage.place(relx=0.97, rely=0.97, anchor=tk.SE)
        else:
            self.scrambleImage.place_forget()

    @staticmethod
    def split_scramble(scramble, lines):
        # The original Tk layout includes the final line break from the reserve.
        # Insert each additional break after the nearest space in its original order.
        width = len(scramble) // lines
        for row in range(1, lines):
            pos = width * row
            end = next((i + 1 for i in (pos, pos + 1, pos - 1, pos + 2)
                        if 0 <= i < len(scramble) and scramble[i] == " "), max(0, pos - 1))
            scramble = scramble[:end] + "\n" + scramble[end:]
        return scramble

    def sleep_display(self):
        if self.keyboard:
            return
        call(["xset", "s", "1"])
        self.root.after(1000, call, ["xset", "s", "0"])

    def exit(self):
        # Panel teardown can follow an explicit Exit or a window-manager close.
        if self._closed:
            return
        self._closed = True
        # A deferred bound method would retain this window until cyclic GC.
        self._pending_menu = None
        # A lost X connection or a failing pad must not skip the final save.
        with ExitStack() as cleanup:
            cleanup.callback(self.session.close)
            for pad in reversed(self.events.pads):
                cleanup.callback(pad.close)
            cleanup.callback(self.root.destroy)
            self.root.after_cancel(self._tick)
            if getattr(self, "_retry", None):
                self.root.after_cancel(self._retry)

    def shutdown(self):
        if not self.keyboard:
            self.session.flush()
            call(["systemctl", "poweroff"])


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["keyboard"], ["panel"]):
        raise SystemExit("Choose 'keyboard', 'panel', or no argument for GPIO.")
    keyboard = sys.argv[1:] == ["keyboard"]
    try:
        with exclusive(data_home() / ("desktop" if keyboard else "wired")):
            if sys.argv[1:] == ["panel"]:
                from framebuffer import run_panel

                run_panel(Stopwatch)
            else:
                Stopwatch(keyboard=keyboard).root.mainloop()
    except (OSError, RuntimeError, ValueError, tk.TclError) as error:
        sys.exit(str(error))
