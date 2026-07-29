from lxml import etree

from src.event_normalizer import EventDeduplicator, normalize_event, should_forward_topic


def test_normalize_event_extracts_core_fields():
    raw = {
        "Topic": {"_value_1": "tns1:RuleEngine/CellMotionDetector/Motion"},
        "Message": {
            "PropertyOperation": "Changed",
            "UtcTime": "2026-07-26T08:00:00Z",
            "Source": {"SimpleItem": [{"Name": "VideoSourceConfigurationToken", "Value": "Cam1"}]},
        },
    }

    normalized = normalize_event(raw, nvr_host="nvr.local")

    assert normalized["topic"] == "tns1:RuleEngine/CellMotionDetector/Motion"
    assert normalized["operation"] == "Changed"
    assert normalized["source"] == "Cam1"
    assert normalized["source_data"]["VideoSourceConfigurationToken"] == "Cam1"
    assert normalized["nvr_host"] == "nvr.local"


def test_normalize_event_topic_defaults_when_value_missing():
    raw = {
        "Topic": {
            "_value_1": None,
            "Dialect": "http://www.onvif.org/ver10/tev/topicExpression/ConcreteSet",
        },
        "Message": {
            "PropertyOperation": "Changed",
            "UtcTime": "2026-07-26T08:00:00Z",
        },
    }

    normalized = normalize_event(raw, nvr_host="nvr.local")

    assert normalized["topic"] == "ConcreteSet"


def test_topic_filter_forwards_matching_topics():
    event = {"topic": "tns1:RuleEngine/CellMotionDetector/Motion"}
    assert should_forward_topic(event, "Motion,Alarm")
    assert not should_forward_topic(event, "Audio")


def test_deduplicator_blocks_same_event_within_window():
    event = {
        "topic": "motion",
        "source": "Cam1",
        "operation": "Changed",
        "nvr_host": "nvr.local",
    }

    dedupe = EventDeduplicator(window_seconds=60)
    assert dedupe.is_duplicate(event) is False
    assert dedupe.is_duplicate(event) is True


def test_normalize_event_extracts_xml_message_fields():
    message_xml = etree.fromstring(
        b"""
        <Message xmlns="http://www.onvif.org/ver10/schema">
            <UtcTime>2026-07-26T15:39:29.732603+00:00</UtcTime>
            <PropertyOperation>Changed</PropertyOperation>
            <Source>
                <SimpleItem Name="VideoSourceConfigurationToken" Value="Cam1"/>
                <SimpleItem Name="InputToken" Value="Alarm1"/>
            </Source>
        </Message>
        """
    )

    raw = {
        "Topic": {
            "_value_1": None,
            "Dialect": "http://www.onvif.org/ver10/tev/topicExpression/ConcreteSet",
            "_attr_1": {},
        },
        "Message": {"_value_1": message_xml},
    }

    normalized = normalize_event(raw, nvr_host="nvr.local")

    assert normalized["timestamp"] == "2026-07-26T15:39:29.732603+00:00"
    assert normalized["operation"] == "Changed"
    assert normalized["source"] == "Cam1"
    assert normalized["source_data"]["VideoSourceConfigurationToken"] == "Cam1"
    assert normalized["source_data"]["InputToken"] == "Alarm1"
    assert normalized["topic"] == "ConcreteSet"
