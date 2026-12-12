"""Populate AFX widgets immediately, including GUI-only keywords."""
from abaqusGui import AFXTextField as NativeTextField,FXCheckButton as NativeCheckButton


def text_field(parent,columns,label,keyword,selector=0):
    widget=NativeTextField(parent,columns,label,keyword,selector)
    widget.setText(str(keyword.getValue()))
    return widget


def check_button(parent,label,keyword,selector=0):
    widget=NativeCheckButton(parent,label,keyword,selector)
    widget.setCheck(bool(keyword.getValue()))
    return widget
