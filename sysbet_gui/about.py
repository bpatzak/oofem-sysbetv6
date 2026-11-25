"""About box of the application."""
import platform

import matplotlib
import PySide6
from PySide6.QtWidgets import QMessageBox

from .appinfo import APP_NAME, APP_TITLE, COPYRIGHT, VERSION


def show_about(parent, oofem_exe=None):
    """Shows the application name, version, copyright, OOFEM and library versions."""
    oofem = oofem_exe or "not found (set it in File → Settings)"
    QMessageBox.about(
        parent, f"About {APP_NAME}",
        f"<h3>{APP_NAME} {VERSION}</h3>"
        f"<p>{APP_TITLE}.</p>"
        "<p>Coupled moisture transport and mechanical analysis of concrete prisms of "
        "several sizes with the finite element program "
        "<a href='https://www.oofem.org'>OOFEM</a>, with comparison to experimental "
        "data.</p>"
        f"<p>{COPYRIGHT}</p>"
        "<p style='color:#666666'><small>"
        f"OOFEM executable: {oofem}<br>"
        f"Python {platform.python_version()}, PySide6 {PySide6.__version__}, "
        f"matplotlib {matplotlib.__version__}</small></p>")
