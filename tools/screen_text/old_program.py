"""A stand-in for an old hospital program: it draws its own buttons, so Windows
can't say what they are called. It writes down which one was really pressed.
Invented patients. Commands come as lines on standard input, for the check."""
import sys
import threading
import time
import tkinter as tk

out = open(sys.argv[1], "a", encoding="utf-8", buffering=1)
root = tk.Tk()
root.title("Old Ward Program")
root.geometry("760x480+120+90")
c = tk.Canvas(root, width=760, height=480, bg="#d9d5c9", highlightthickness=0)
c.pack()
PEOPLE = ["Bed 1   Asha P.   fever", "Bed 2   Bimal K.   cough", "Bed 3   Chhaya D.   pain"]
state = {"patient": 0, "saved": 0, "clock": False, "extra": ""}
BUTTONS = [("Save", 40, 380), ("Save as", 180, 380), ("Next patient", 330, 380), ("Remarks", 520, 380), ("Print", 40, 430), ("Print", 640, 430), ("Lock", 180, 430)]


def draw():
    c.delete("all")
    c.create_rectangle(20, 60, 740, 330, fill="#fffdf5", outline="#8a8470")
    c.create_text(40, 90, anchor="w", text=PEOPLE[state["patient"]], font=("Arial", 15))
    c.create_text(40, 140, anchor="w", text=f"Saved {state['saved']} times", font=("Arial", 12))
    c.create_text(40, 190, anchor="w", text=state["extra"], font=("Arial", 12))
    if state["clock"]:
        c.create_text(730, 30, anchor="e", text=time.strftime("%H:%M:%S"), font=("Arial", 13))
    for name, x, y in BUTTONS:
        c.create_rectangle(x, y, x + 110, y + 32, fill="#c4beac", outline="#6d6856")
        c.create_text(x + 55, y + 16, text=name, font=("Arial", 11))


def hit(e):
    for name, x, y in BUTTONS:
        if x <= e.x <= x + 110 and y <= e.y <= y + 32:
            out.write(name + "\n")
            if name == "Next patient":
                state["patient"] = (state["patient"] + 1) % len(PEOPLE)
            if name == "Save":
                state["saved"] += 1
            return draw()
    out.write("missed\n")


def tick():
    if state["clock"]:
        draw()
    root.after(1000, tick)


top = []


def order(line):
    if line == "clock":
        state["clock"] = not state["clock"]
    elif line == "other patient":
        state["patient"] = (state["patient"] + 1) % len(PEOPLE)
    elif line.startswith("say "):
        state["extra"] = line[4:]
    elif line == "cover":
        t = tk.Toplevel(root)
        t.overrideredirect(True)
        t.attributes("-topmost", True, "-alpha", 0.02)  # nearly invisible: only the last check can notice it
        t.geometry(f"760x480+{root.winfo_rootx()}+{root.winfo_rooty()}")
        top.append(t)
    elif line == "uncover":
        top.pop().destroy()
    elif line == "move":
        root.geometry("+220+140")
    elif line == "quit":
        root.destroy()
        return
    draw()


def listen():
    for line in sys.stdin:
        root.after(0, order, line.strip())


threading.Thread(target=listen, daemon=True).start()
c.bind("<Button-1>", hit)
draw()
tick()
root.mainloop()
