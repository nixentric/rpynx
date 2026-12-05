# A SYL-like (2026-11-30) name screen: a returnable field whose screen has a
# focusable button but no reachable OK. A must reopen the keyboard to edit; Y
# must submit the field (compat checks inputbtn-a / inputbtn-y).
default name_input_field = "Syd"

screen inputbuttons():
    vbox:
        align (0.5, 0.5)
        input value VariableInputValue("name_input_field", returnable=True)
        textbutton "Show keyboard" action NullAction()

label start:
    return

label splashscreen:
    $ name = renpy.call_screen("inputbuttons")
    python:
        import os
        with open(os.environ["RSL_RESULT"], "w") as f:
            f.write("name=%r\n" % name)
        renpy.quit()
