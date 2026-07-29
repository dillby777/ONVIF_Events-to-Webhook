from src.event_normalizer import format_event_text


def test_format_event_text_contains_timestamp_and_source_only():
    event = {
        "timestamp": "2026-07-26T08:00:00Z",
        "topic": "tns1:RuleEngine/CellMotionDetector/Motion",
        "source": "Cam1",
        "operation": "Changed",
        "nvr_host": "nvr.local",
        "source_data": {},
    }

    text = format_event_text(event)

    assert text == "[ONVIF] 2026-07-26T08:00:00Z | source=Cam1"


def test_format_event_text_prefers_source_data_when_available():
    event = {
        "timestamp": "2026-07-26T08:00:00Z",
        "source": "Cam1",
        "source_data": {
            "VideoSourceConfigurationToken": "Cam1",
            "InputToken": "Alarm1",
        },
    }

    text = format_event_text(event)

    assert text == (
        "[ONVIF] 2026-07-26T08:00:00Z | "
        'source={"InputToken":"Alarm1","VideoSourceConfigurationToken":"Cam1"}'
    )
