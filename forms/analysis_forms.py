"""Analysis request form (DFD 4.1 Select Analysis). Choices for departments and survey periods
are filled in by the route from the data, never hard-coded."""
from flask_wtf import FlaskForm
from wtforms import RadioField, SelectField, SubmitField

from analysis.attrition import FACTORS
from analysis.filters import AGE_BANDS
from analysis.variables import label

ANY = ("", "Any")


class AnalysisForm(FlaskForm):
    source = RadioField("Data source", choices=[
        ("historical", "Historical dataset (IBM HR, synthetic benchmark data)"),
        ("survey", "Live survey data"),
    ], default="historical", description="The two sources are analysed separately and never combined.")
    survey_period = SelectField("Survey period (live survey only)", choices=[], validate_choice=False)
    department = SelectField("Department", choices=[ANY], validate_choice=False)
    gender = SelectField("Gender (historical only)", choices=[ANY, ("Male", "Male"), ("Female", "Female")])
    age_band = SelectField("Age band (historical only)", choices=[ANY] + [(b, b) for b in AGE_BANDS])
    job_level = SelectField("Job level", choices=[ANY] + [(str(i), str(i)) for i in range(1, 6)])
    overtime = SelectField("OverTime", choices=[ANY, ("yes", "Yes"), ("no", "No")])
    stratify_factor = SelectField("Stratify by Job Level (attrition only, optional)",
                                  choices=[("", "No stratification")] + [(f, label(f)) for f in FACTORS],
                                  validate_choice=False,  # optional; AttritionAnalysis checks the value
                                  description="Repeats the chosen factor × Attrition test within each job level.")
    submit = SubmitField("Run analysis")

    def filters(self) -> dict:
        return {"department": self.department.data, "gender": self.gender.data, "age_band": self.age_band.data,
                "job_level": self.job_level.data, "overtime": self.overtime.data}
