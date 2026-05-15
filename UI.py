# UI for Jetson

import tkinter as tk
import ttkbootstrap as ttk
import json
import os
from PIL import Image, ImageTk

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONTROL_FILE = os.path.join(BASE_DIR, "control_state.json")

control_state = {
    "mic_on": True,
    "head_on": True,
    "suppression_on": True,
    "left_mic": 100,
    "right_mic": 100,
    "headphone": 100,
}

def save_control_state():
    with open(CONTROL_FILE, "w") as f:
        json.dump(control_state, f)
        
save_control_state()

mic_is_on = True
def mic_toggle():
    global mic_is_on
    
    mic_is_on = not mic_is_on
    control_state["mic_on"] = mic_is_on
    save_control_state()
    
    if mic_is_on:
        Mic_Mute_button.config(image=Mic_Ima)
    else:
        Mic_Mute_button.config(image=Mic_Ima_on)

head_is_on = True
def head_toggle():
    global head_is_on
    
    head_is_on = not head_is_on
    control_state["head_on"] = head_is_on
    save_control_state()
    
    if head_is_on:
        Audio_Mute_button.config(image=Headphone_Ima)
    else:
        Audio_Mute_button.config(image=Headphone_Ima_on)

sup_is_on = True
def sup_toggle():
    global sup_is_on
    
    sup_is_on = not sup_is_on
    control_state["suppression_on"] = sup_is_on
    save_control_state()
    
    if sup_is_on:
        Sup_button.config(image=Sup_Ima)
    else:
        Sup_button.config(image=Sup_Ima_on)

def update_left_mic(value):
    value = int(float(value))
    l_mic_int.set(value)
    l_mic_percent.set(str(value) + "%")
    control_state["left_mic"] = value
    save_control_state()

def update_right_mic(value):
    value = int(float(value))
    r_mic_int.set(value)
    r_mic_percent.set(str(value) + "%")
    control_state["right_mic"] = value
    save_control_state()

def update_headphone(value):
    value = int(float(value))
    head_int.set(value)
    head_percent.set(str(value) + "%")
    control_state["headphone"] = value
    save_control_state()

# Window
window = ttk.Window(themename = 'cyborg')
window.title('Voice Isolation') # Name of the window
#window.geometry('10000x10000') # Size of the window

# For automatic full screen
window.attributes('-fullscreen', True)

title_label = ttk.Label(window, text = 'VINCH : Interface Audio Control',font = ('Calibri',35, 'bold'))
title_label.pack(pady = 15)

# Close button auto-hide
def hide_close_button():
    close_button.place_forget()

def show_close_button(event=None):
    close_button.place(x=985, y=15, width=35, height=35)
    window.after(4000, hide_close_button)  # hide after 4 seconds

close_button = tk.Button(
    window,
    text="X",
    command=window.destroy,
    font=("Calibri", 18, "bold"),
    fg="white",
    bg="#060606",
    activebackground="#202020",
    activeforeground="white",
    borderwidth=0,
    highlightthickness=0
)

# Show at startup, then hide after few seconds
show_close_button()

# Image of Icons
Sup_label = ttk.Label(window, text = 'Suppression',font = ('Calibri', 22, 'bold'))
MIC_label = ttk.Label(window, text = 'Microphone',font = ('Calibri', 22, 'bold'))
HEAD_label = ttk.Label(window, text = 'Headphone',font = ('Calibri', 22, 'bold'))


# Sets Images #

ICON_SIZE = (275, 275)

def load_icon(path):
    img = Image.open(path)
    img = img.resize(ICON_SIZE, Image.LANCZOS)
    return ImageTk.PhotoImage(img)

# Toggle OFF Image
Mic_Ima = load_icon('O_MIC.png')
Sup_Ima = load_icon('O_SOUND.png')
Headphone_Ima = load_icon('O_HEAD.png')

# Toggle ON Images
Mic_Ima_on = load_icon('MIC.png')
Sup_Ima_on = load_icon('SOUND.png')
Headphone_Ima_on = load_icon('HEAD.png')

print("MIC:", Mic_Ima.width(), Mic_Ima.height())
print("O_MIC:", Mic_Ima_on.width(), Mic_Ima_on.height())

print("SOUND:", Sup_Ima.width(), Sup_Ima.height())
print("O_SOUND:", Sup_Ima_on.width(), Sup_Ima_on.height())

print("HEAD:", Headphone_Ima.width(), Headphone_Ima.height())
print("O_HEAD:", Headphone_Ima_on.width(), Headphone_Ima_on.height())

# 3 Button Inputs #
# Clickable icon labels instead of buttons
Sup_button = tk.Label(window, image=Sup_Ima, bd=0, highlightthickness=0, bg="#060606")
Mic_Mute_button = tk.Label(window, image=Mic_Ima, bd=0, highlightthickness=0, bg="#060606")
Audio_Mute_button = tk.Label(window, image=Headphone_Ima, bd=0, highlightthickness=0, bg="#060606")

# make them clickable
Sup_button.bind("<Button-1>", lambda e: sup_toggle())
Mic_Mute_button.bind("<Button-1>", lambda e: mic_toggle())
Audio_Mute_button.bind("<Button-1>", lambda e: head_toggle())

# place them directly on the window
ICON_BLOCK_Y = 200
ICON_LABEL_Y = 352

SUP_X = 180
MIC_X = 512
HEAD_X = 844

# Icon images
Sup_button.place(x=SUP_X, y=ICON_BLOCK_Y, anchor='center')
Mic_Mute_button.place(x=MIC_X, y=ICON_BLOCK_Y, anchor='center')
Audio_Mute_button.place(x=HEAD_X, y=ICON_BLOCK_Y, anchor='center')

# Icon labels centered under each icon
Sup_label.place(x=SUP_X, y=ICON_LABEL_Y, anchor='center')
MIC_label.place(x=MIC_X, y=ICON_LABEL_Y, anchor='center')
HEAD_label.place(x=HEAD_X, y=ICON_LABEL_Y, anchor='center')


# Int-Variables for R&L MIC and Headphone volume. Also set system volume
r_mic_int = tk.IntVar(value = 100)
l_mic_int = tk.IntVar(value = 100)
head_int = tk.IntVar(value = 100)

l_mic_percent = tk.StringVar(value="100%")
r_mic_percent = tk.StringVar(value="100%")
head_percent = tk.StringVar(value="100%")

# % label string from int
L_MIC_label = ttk.Label(window, textvariable = l_mic_percent, font = ('Calibri', 23, 'bold'))
R_MIC_label = ttk.Label(window, textvariable = r_mic_percent, font = ('Calibri', 23, 'bold'))
P_HEAD_label = ttk.Label(window, textvariable = head_percent, font = ('Calibri', 23, 'bold'))

# Labels of Sliders
L_MIC_label_t = ttk.Label(window, text = 'Left Microphone', font = ('Calibri', 22, 'bold'))
R_MIC_label_t = ttk.Label(window, text = 'Right Microphone', font = ('Calibri', 22, 'bold'))
S_HEAD_label_t = ttk.Label(window, text = 'Headset Volume', font = ('Calibri', 22, 'bold'))

# 3 Sliders
L_MIC_scale = tk.Scale(window, from_=1, to=100, orient="horizontal",
                       variable=l_mic_int,
                       length=410,
                       width=30,
                       sliderlength=45,
                       showvalue=False,
                       command=update_left_mic)


R_MIC_scale = tk.Scale(window, from_=1, to=100, orient="horizontal",
                       variable=r_mic_int,
                       length=410,
                       width=30,
                       sliderlength=45,
                       showvalue=False,
                       command=update_right_mic)


HEAD_scale = tk.Scale(window, from_=1, to=100, orient="horizontal",
                      variable=head_int,
                      length=410,
                      width=30,
                      sliderlength=45,
                      showvalue=False,
                      command=update_headphone)


# Change only these two numbers to move the whole slider block
SLIDER_BLOCK_X = 0
SLIDER_BLOCK_Y = 0

def slider_block_place(widget, x, y):
    widget.place(x=x + SLIDER_BLOCK_X, y=y + SLIDER_BLOCK_Y)

# Placement of sliders
slider_block_place(L_MIC_scale, 450, 410)
slider_block_place(R_MIC_scale, 450, 480)
slider_block_place(HEAD_scale, 450, 550)

# Placement Labels of Sliders
slider_block_place(L_MIC_label_t, 80, 405)
slider_block_place(R_MIC_label_t, 80, 475)
slider_block_place(S_HEAD_label_t, 80, 545)

# Label of %
slider_block_place(L_MIC_label, 870, 407)
slider_block_place(R_MIC_label, 870, 477)
slider_block_place(P_HEAD_label, 870, 545)

window.bind("<Escape>", lambda e: window.destroy())

# Touch/click empty space to show close button again
window.bind("<Button-1>", show_close_button)

# Run
window.mainloop()


