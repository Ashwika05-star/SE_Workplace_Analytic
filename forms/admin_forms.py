"""WTForms for the admin module. Field checks live here; business rules live in AdminController."""
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import (
    BooleanField,
    EmailField,
    FloatField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Email, EqualTo, InputRequired, Length, Optional, Regexp

STAFF_ROLE_CHOICES = [("hr", "HR Manager"), ("admin", "Administrator")]
ALL_ROLE_CHOICES = [("employee", "Employee")] + STAFF_ROLE_CHOICES
USERNAME_RULE = Regexp(r"^[A-Za-z0-9_.-]+$", message="Use letters, numbers, dots, dashes or underscores.")


class UserCreateForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(min=3, max=64), USERNAME_RULE])
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    role = SelectField("Role", choices=STAFF_ROLE_CHOICES,
                       description="Employees register themselves with the code issued by HR.")
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm password", validators=[DataRequired(), EqualTo("password", message="Passwords must match.")]
    )
    submit = SubmitField("Create user")


class UserEditForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    role = SelectField("Role", choices=ALL_ROLE_CHOICES)
    submit = SubmitField("Save changes")


class ResetPasswordForm(FlaskForm):
    password = PasswordField("New password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm new password", validators=[DataRequired(), EqualTo("password", message="Passwords must match.")]
    )
    submit = SubmitField("Reset password")


class DepartmentForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired(), Length(max=100)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Save")


class SettingsForm(FlaskForm):
    # InputRequired (not DataRequired) on numbers: DataRequired treats 0 as "empty", which
    # would hide the real problem ("must be between ...") behind "This field is required".
    alpha = FloatField("Significance level (alpha)", validators=[InputRequired()],
                       description="Between 0.001 and 0.10. Default 0.05.")
    correction_method = SelectField(
        "Multiple-comparison correction",
        choices=[("benjamini_hochberg", "Benjamini–Hochberg (false discovery rate)"),
                 ("bonferroni", "Bonferroni (family-wise error rate)")],
    )
    min_sample_size = IntegerField("Minimum sample size", validators=[InputRequired()],
                                   description="Below this n, only descriptive statistics are shown.")
    min_group_size = IntegerField("Minimum group size", validators=[InputRequired()],
                                  description="Smaller groups are not tested, and survey results are hidden for privacy.")
    survey_open = BooleanField("Survey open for responses")
    current_survey_period = StringField("Current survey period", validators=[DataRequired(), Length(max=10)],
                                        description="Format YYYY-Qn, e.g. 2026-Q4.")
    organization_name = StringField("Organization name", validators=[DataRequired(), Length(max=100)])
    submit = SubmitField("Save settings")


class BackupForm(FlaskForm):
    note = StringField("Note (optional)", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Create backup")


class RestoreUploadForm(FlaskForm):
    backup_file = FileField(
        "Backup file",
        validators=[FileRequired(), FileAllowed(["db", "sqlite", "sqlite3"], "Backup files must be .db, .sqlite or .sqlite3.")],
    )
    submit = SubmitField("Validate and restore")


class ConfirmForm(FlaskForm):
    """Empty form for one-click POST actions (activate, delete, archive...): carries the CSRF token."""
