"""Forms for dataset import and cleaning (Section 7)."""
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import StringField, SubmitField
from wtforms.validators import Length, Optional

from utils.dataset_validation import CLEANING_OPTIONS, CLEANING_ORDER

from .fields import MultiCheckboxField


class DatasetUploadForm(FlaskForm):
    name = StringField("Dataset name", validators=[Optional(), Length(max=120)],
                       description="Optional. Defaults to the file name.")
    csv_file = FileField("CSV file", validators=[FileRequired(), FileAllowed(["csv"], "Only .csv files can be uploaded.")],
                         description="Maximum 10 MB. The original file is kept unchanged.")
    submit = SubmitField("Upload and validate")


class CleaningForm(FlaskForm):
    options = MultiCheckboxField(
        "Cleaning options",
        choices=[(key, CLEANING_OPTIONS[key]) for key in CLEANING_ORDER],
        description="Applied in the order shown. There is no option to fill in missing values (no imputation).",
    )
    submit = SubmitField("Preview cleaning")
