"""Regenerate the CSV fixtures in this folder: `python tests/data/make_fixtures.py`.

Values follow simple formulas of the row index i (0..39) so tests can hand-check every
statistic. Column order and names match the IBM HR Attrition CSV.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLUMNS = ["Age", "Attrition", "BusinessTravel", "DailyRate", "Department", "DistanceFromHome", "Education",
           "EducationField", "EmployeeCount", "EmployeeNumber", "EnvironmentSatisfaction", "Gender", "HourlyRate",
           "JobInvolvement", "JobLevel", "JobRole", "JobSatisfaction", "MaritalStatus", "MonthlyIncome",
           "MonthlyRate", "NumCompaniesWorked", "Over18", "OverTime", "PercentSalaryHike", "PerformanceRating",
           "RelationshipSatisfaction", "StandardHours", "StockOptionLevel", "TotalWorkingYears",
           "TrainingTimesLastYear", "WorkLifeBalance", "YearsAtCompany", "YearsInCurrentRole",
           "YearsSinceLastPromotion", "YearsWithCurrManager"]


def row(i: int) -> dict:
    years_at_company = i % 10
    hike = 11 + i % 10
    return {
        "Age": 25 + i,                                       # 25..64
        "Attrition": "Yes" if i % 4 == 0 else "No",          # 10 Yes / 30 No
        "BusinessTravel": ["Travel_Rarely", "Travel_Frequently", "Non-Travel"][i % 3],
        "DailyRate": 800,
        "Department": ["Sales", "Research & Development", "Human Resources"][i % 3],
        "DistanceFromHome": i % 10 + 1,
        "Education": i % 5 + 1,
        "EducationField": ["Life Sciences", "Medical", "Marketing", "Technical Degree", "Other"][i % 5],
        "EmployeeCount": 1,
        "EmployeeNumber": i + 1,
        "EnvironmentSatisfaction": i % 4 + 1,
        "Gender": "Male" if i % 2 == 0 else "Female",
        "HourlyRate": 50,
        "JobInvolvement": (i + 1) % 4 + 1,
        "JobLevel": i % 5 + 1,
        "JobRole": ["Sales Executive", "Research Scientist", "Laboratory Technician", "Manager"][i % 4],
        "JobSatisfaction": i // 10 + 1,                      # 1,1,..(10x) 2..(10x) 3 4 -> mean 2.5
        "MaritalStatus": ["Single", "Married", "Divorced"][i % 3],
        "MonthlyIncome": 2000 + 100 * i,
        "MonthlyRate": 10000,
        "NumCompaniesWorked": i % 5,
        "Over18": "Y",
        "OverTime": "Yes" if i % 3 == 0 else "No",           # 14 Yes / 26 No
        "PercentSalaryHike": hike,
        "PerformanceRating": 4 if hike >= 20 else 3,         # 4 rows rated 4
        "RelationshipSatisfaction": (i + 2) % 4 + 1,
        "StandardHours": 80,
        "StockOptionLevel": i % 4,
        "TotalWorkingYears": 10 + i % 10,
        "TrainingTimesLastYear": i % 7,
        "WorkLifeBalance": (i + 3) % 4 + 1,
        "YearsAtCompany": years_at_company,
        "YearsInCurrentRole": years_at_company // 2,
        "YearsSinceLastPromotion": years_at_company // 3,
        "YearsWithCurrManager": years_at_company // 2,
    }


def write(name: str, rows: list, columns=COLUMNS) -> None:
    with open(HERE / name, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    valid = [row(i) for i in range(40)]
    write("valid_sample.csv", valid)

    # Data rows 3 and 7 have blanks (JobSatisfaction, MonthlyIncome).
    missing = [dict(r) for r in valid[:10]]
    missing[2]["JobSatisfaction"] = ""
    missing[6]["MonthlyIncome"] = ""
    write("missing_values.csv", missing)

    # Row 11 is an exact copy of row 2; row 12 reuses EmployeeNumber 5 with different data.
    dups = [dict(r) for r in valid[:10]]
    dups.append(dict(valid[1]))
    reused = dict(valid[11])
    reused["EmployeeNumber"] = 5
    dups.append(reused)
    write("duplicates.csv", dups)

    # Row 2 JobSatisfaction 5; row 4 Age 15; row 6 Attrition 'Maybe'; row 8 MonthlyIncome 'abc';
    # row 9 Gender 'male ' (fixable by normalising); row 10 YearsInCurrentRole > YearsAtCompany (warning).
    invalid = [dict(r) for r in valid[:10]]
    invalid[1]["JobSatisfaction"] = 5
    invalid[3]["Age"] = 15
    invalid[5]["Attrition"] = "Maybe"
    invalid[7]["MonthlyIncome"] = "abc"
    invalid[8]["Gender"] = "male "
    invalid[9]["YearsInCurrentRole"] = 12
    write("invalid_values.csv", invalid)

    # JobSatisfaction and Attrition columns removed.
    write("missing_columns.csv", valid[:5], [c for c in COLUMNS if c not in ("JobSatisfaction", "Attrition")])


if __name__ == "__main__":
    main()
