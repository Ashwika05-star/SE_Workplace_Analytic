"""Forms for HR employee management and performance reviews."""
from flask_wtf import FlaskForm
from wtforms import DateField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

RATING_CHOICES = [(1, "1 — Low"), (2, "2 — Good"), (3, "3 — Excellent"), (4, "4 — Outstanding")]


class EmployeeForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=120)])
    department_id = SelectField("Department", coerce=int, validators=[DataRequired()])
    job_role = StringField("Job role", validators=[DataRequired(), Length(max=100)])
    job_level = SelectField("Job level", coerce=int, choices=[(i, str(i)) for i in range(1, 6)])
    date_joined = DateField("Date joined", validators=[DataRequired()])
    employment_status = SelectField("Employment status", choices=[("active", "Active"), ("left", "Left")])
    exit_date = DateField("Exit date", validators=[Optional()], description="Required when the status is Left.")
    submit = SubmitField("Save employee")


class PerformanceReviewForm(FlaskForm):
    review_period = StringField("Review period", validators=[DataRequired(), Length(max=10)],
                                description="Format YYYY-Qn, e.g. 2026-Q4. One review per employee per period.")
    rating = SelectField("Rating", coerce=int, choices=RATING_CHOICES)
    comments = TextAreaField("Comments", validators=[Optional(), Length(max=2000)])
    submit = SubmitField("Save review")
