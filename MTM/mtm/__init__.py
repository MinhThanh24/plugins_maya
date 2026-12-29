"""Maya Toolset Manager. Usage: import mtm; mtm.show()"""
def show():
    from . import ui
    return ui.show()

def restore():
    from . import ui
    ui.restore()
