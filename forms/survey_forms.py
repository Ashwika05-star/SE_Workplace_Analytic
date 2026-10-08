"""Employee survey and feedback forms. Questions and scale labels come from the variable
registry (analysis/variables.py) so the survey always matches the IBM scales."""
from flask_wtf import FlaskForm
from wtforms import RadioField, SelectField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, InputRequired, Length

from analysis.variables import OVERTIME_QUESTION, SURVEY_QUESTIONS, get
from controllers.survey_controller import FEEDBACK_CATEGORIES


def _scale(item: str) -> RadioField:
    labels = get(item).scale_labels
    return RadioField(SURVEY_QUESTIONS[item], coerce=int, validators=[InputRequired("Please choose an answer.")],
                      choices=[(value, f"{value} — {text}") for value, text in labels.items()])


class SurveyForm(FlaskForm):
    environment_satisfaction = _scale("environment_satisfaction")
    job_satisfaction = _scale("job_satisfaction")
    relationship_satisfaction = _scale("relationship_satisfaction")
    work_life_balance = _scale("work_life_balance")
    job_involvement = _scale("job_involvement")
    overtime = RadioField(OVERTIME_QUESTION, coerce=int, choices=[(1, "Yes"), (0, "No")],
                          validators=[InputRequired("Please choose an answer.")])
    submit = SubmitField("Submit survey")

    def answers(self) -> dict:
        return {name: self[name].data for name in ("environment_satisfaction", "job_satisfaction",
                                                    "relationship_satisfaction", "work_life_balance",
                                                    "job_involvement", "overtime")}


class FeedbackForm(FlaskForm):
    category = SelectField("Category", choices=[(c, c) for c in FEEDBACK_CATEGORIES])
    message = TextAreaField("Message", validators=[DataRequired(), Length(min=5, max=2000)])
    submit = SubmitField("Send feedback")
