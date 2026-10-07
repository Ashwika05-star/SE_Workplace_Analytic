"""Custom WTForms fields shared by several forms."""
from wtforms import SelectMultipleField
from wtforms.widgets import CheckboxInput, ListWidget


class MultiCheckboxField(SelectMultipleField):
    """A list of checkboxes (one per choice) that submits the ticked values as a list.

    Unticking everything is valid, so pre_validate does not demand a selection.
    """

    widget = ListWidget(prefix_label=False)
    option_widget = CheckboxInput()
