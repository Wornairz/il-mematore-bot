"""Short callback IDs. The actual choices live in the private chat."""
from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def welcome(ui):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(ui.examples_button, callback_data="examples"),
        InlineKeyboardButton(ui.help_button, callback_data="help"),
    ]])


def templates(ui, choices):
    count = len(choices.templates)
    rows = [[
        InlineKeyboardButton(ui.use_button if count == 1 else str(i), callback_data=f"pick:{i}")
        for i in range(1, count + 1)
    ]]
    if choices.remaining:
        rows.append([InlineKeyboardButton(ui.more_button, callback_data="more")])
    return InlineKeyboardMarkup(rows)


def meme(ui):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(ui.edit_button, callback_data="edit"),
         InlineKeyboardButton(ui.change_button, callback_data="change")],
        [InlineKeyboardButton(ui.variant_button, callback_data="variant")],
    ])
