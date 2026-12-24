"""Fly the model with a gamepad or the keyboard. Run: py -3.13 play.py   (needs pygame)

Left and right bank, down lifts the nose, up lowers it. Start or Enter puts you back on
the approach. Touch down on the runway with the wings and the nose nearly level.
"""
import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame
from pygame._sdl2 import controller

import check
import flight as f
import ground as g
from preview import CRASHED, PALETTE

BUTTONS = {"left": (pygame.K_LEFT, pygame.CONTROLLER_BUTTON_DPAD_LEFT),
           "right": (pygame.K_RIGHT, pygame.CONTROLLER_BUTTON_DPAD_RIGHT),
           "up": (pygame.K_UP, pygame.CONTROLLER_BUTTON_DPAD_UP),
           "down": (pygame.K_DOWN, pygame.CONTROLLER_BUTTON_DPAD_DOWN),
           "start": (pygame.K_RETURN, pygame.CONTROLLER_BUTTON_START)}
STICK = 12000               # of 32767: how far the left stick has to move to count


def pressed(pads):
    keys = pygame.key.get_pressed()
    held = {name: keys[key] or any(p.get_button(button) for p in pads) for name, (key, button) in BUTTONS.items()}
    for pad in pads:
        x, y = pad.get_axis(pygame.CONTROLLER_AXIS_LEFTX), pad.get_axis(pygame.CONTROLLER_AXIS_LEFTY)
        held["left"] |= x < -STICK
        held["right"] |= x > STICK
        held["up"] |= y < -STICK
        held["down"] |= y > STICK
    return f.Buttons(**{name: bool(value) for name, value in held.items()})


def main():
    pygame.init()
    controller.init()
    screen = pygame.display.set_mode((g.WIDTH, g.HEIGHT), pygame.SCALED | pygame.RESIZABLE)
    picture = pygame.Surface((g.WIDTH, g.HEIGHT), depth=8)
    clock = pygame.time.Clock()
    pads, state, frame, late = [], f.START, g.frame_setup(f.START), 0
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT or event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return pygame.quit()
            if event.type in (pygame.CONTROLLERDEVICEADDED, pygame.CONTROLLERDEVICEREMOVED):
                pads = [controller.Controller(i) for i in range(pygame.joystick.get_count()) if controller.is_controller(i)]
        # The chip moves 60 times a second. If this computer draws fewer pictures, move
        # several times for each.
        late = min(late + clock.tick(60) * 60 / 1000, 6)
        while late >= 1:
            state = f.fly(state, pressed(pads), frame.d.dx)
            frame = g.frame_setup(state)
            late -= 1
        picture.set_palette((CRASHED if state.crashed else PALETTE) + [(0, 0, 0)] * 250)
        pygame.surfarray.blit_array(picture, check.by_division(state, frame).T)
        screen.blit(picture, (0, 0))
        pygame.display.flip()
        pygame.display.set_caption("Crashed: press Enter or start" if state.crashed else
                                   "Landed" if state.landed else f"{clock.get_fps():.0f} pictures a second")


if __name__ == "__main__":
    main()
