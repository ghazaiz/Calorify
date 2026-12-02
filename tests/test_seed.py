from app import create_app
from app.profile.models import Profile, User
from app.reports.service import get_weekly_report


def test_seed_demo_creates_profile_and_seven_days_of_meals():
    app = create_app()
    result = app.test_cli_runner().invoke(
        args=["seed-demo", "--password", "DemoPassword123!"]
    )

    assert result.exit_code == 0
    with app.app_context():
        user = User.query.filter_by(email="demo@example.invalid").one()
        assert Profile.query.filter_by(user_id=user.user_id).count() == 1
        report = get_weekly_report(user.user_id, include_counts=True)
        assert len(report) == 7
        assert all(day["meal_count"] == 4 for day in report)


def test_seed_demo_requires_explicit_replace_for_existing_account():
    app = create_app()
    runner = app.test_cli_runner()
    runner.invoke(args=["seed-demo", "--password", "DemoPassword123!"])

    result = runner.invoke(args=["seed-demo", "--password", "OtherPassword123!"])
    assert result.exit_code == 1
    assert "--replace" in result.output

    replaced = runner.invoke(
        args=["seed-demo", "--password", "OtherPassword123!", "--replace"]
    )
    assert replaced.exit_code == 0
    with app.app_context():
        assert User.query.count() == 1
        assert Profile.query.count() == 1
