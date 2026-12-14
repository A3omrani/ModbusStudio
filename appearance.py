"""Pure color helpers for theme accents."""
import re

ACCENTS = {'Teal':'#168579', 'Blue':'#2563eb', 'Purple':'#9333ea', 'Green':'#248447', 'Orange':'#d97706', 'Red':'#dc2626', 'Pink':'#db2777', 'Cyan':'#0891b2'}
DEFAULT_ACCENT = ACCENTS['Teal']

def valid_color(value):
    return isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value) is not None

def rgb(color):
    return tuple(int(color[i:i+2],16) for i in (1,3,5))

def luminance(color):
    def linear(v):
        x=v/255
        return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    return sum(w*linear(v) for w,v in zip((.2126,.7152,.0722),rgb(color)))

def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)

def blend(a,b,t):
    return '#'+''.join(f'{round(x+(y-x)*t):02x}' for x,y in zip(rgb(a),rgb(b)))

def readable(color, background, minimum=4.5):
    target=max(('#000000','#ffffff'),key=lambda x:contrast(x,background))
    for i in range(101):
        result=blend(color,target,i/100)
        if contrast(result,background)>=minimum:return result
    return target

def accent_theme(base, color):
    if not valid_color(color):color=DEFAULT_ACCENT
    c=dict(base)
    c.update(selection=color, selected_text=max(('#000000','#ffffff'),key=lambda x:contrast(x,color)), accent=readable(color,c['window']), chart=readable(color,c['base']), progress=color, focus=readable(color,c['base'],3), hover=blend(c['button'],color,.22), pressed=blend(c['button'],color,.35))
    return c
