import os

import run_app


def test_configure_streamlit_runtime_disables_development_mode():
    argv = run_app._configure_streamlit_runtime(32123)

    assert os.environ["STREAMLIT_GLOBAL_DEVELOPMENT_MODE"] == "false"
    assert os.environ["STREAMLIT_SERVER_PORT"] == "32123"
    assert "--global.developmentMode=false" in argv
    assert "--server.port=32123" in argv
    assert "--server.showEmailPrompt=false" in argv


def test_app_offline_review_from_checkout():
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    app_file = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(app_file, default_timeout=20).run()
    assert not app.exception
    next(toggle for toggle in app.toggle if toggle.label == "DOAJ lookup").set_value(False)
    app.text_area(key="reference_text").set_value(
        "Doe, J. (2020). Sample study. Abstract and Applied Analysis, 1(2), 3-4."
    )
    next(button for button in app.button if button.label == "Review references").click()
    app.run()

    assert not app.exception
    assert not app.error
    assert len(app.dataframe) == 1
