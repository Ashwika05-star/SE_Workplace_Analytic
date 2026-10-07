"""Forms shared by several modules."""
from flask_wtf import FlaskForm


class ConfirmForm(FlaskForm):
    """Empty form for one-click POST actions (activate, delete, archive...): carries the CSRF token."""
