"! Client for the Nemotron deployment on SAP AI Core (OpenAI-compatible POST /v1/chat/completions).
CLASS zcl_nemotron_client DEFINITION
  PUBLIC
  FINAL
  CREATE PUBLIC.

  PUBLIC SECTION.
    TYPES:
      BEGIN OF ty_answer,
        content           TYPE string,
        "! Filled only when thinking is on and the model reasoned before answering
        reasoning_content TYPE string,
        finish_reason     TYPE string,
      END OF ty_answer.

    TYPES:
      BEGIN OF ty_classification,
        "! Customer whose deployment answered (from its profile)
        customer   TYPE string,
        "! One of that customer's labels, or UNRECOGNIZED
        label      TYPE string,
        "! Matches the audit line in the AI Core deployment logs
        request_id TYPE string,
      END OF ty_classification.

    METHODS constructor
      IMPORTING
        iv_deployment_id  TYPE string
        iv_destination    TYPE rfcdest DEFAULT zcl_aicore_client=>c_default_destination
        iv_oauth_profile  TYPE string  DEFAULT zcl_aicore_client=>c_default_oauth_profile
        iv_resource_group TYPE string  DEFAULT zcl_aicore_client=>c_default_resource_group.

    "! @parameter iv_prompt   | The user's question / instruction
    "! @parameter iv_system   | Optional system instruction (role, rules, output format)
    "! @parameter iv_thinking | abap_true = let the model reason first (better on hard tasks, slower)
    METHODS chat
      IMPORTING
        iv_prompt        TYPE string
        iv_system        TYPE string OPTIONAL
        iv_thinking      TYPE abap_bool DEFAULT abap_false
        iv_max_tokens    TYPE i DEFAULT 512
      RETURNING
        VALUE(rs_answer) TYPE ty_answer
      RAISING
        zcx_aicore.

    "! Customer-specific deployment (nemotron-serving-customer*): classify a text with the customer's own labels.
    "! Pass that customer's resource group to the constructor.
    METHODS classify
      IMPORTING
        iv_text          TYPE string
      RETURNING
        VALUE(rs_result) TYPE ty_classification
      RAISING
        zcx_aicore.

    METHODS health
      RETURNING
        VALUE(rv_json) TYPE string
      RAISING
        zcx_aicore.

  PRIVATE SECTION.
    TYPES:
      BEGIN OF ty_message,
        content           TYPE string,
        reasoning_content TYPE string,
      END OF ty_message,
      BEGIN OF ty_choice,
        message       TYPE ty_message,
        finish_reason TYPE string,
      END OF ty_choice,
      ty_choices TYPE STANDARD TABLE OF ty_choice WITH EMPTY KEY,
      BEGIN OF ty_response,
        choices TYPE ty_choices,
      END OF ty_response.

    DATA mo_client TYPE REF TO zcl_aicore_client.
ENDCLASS.


CLASS zcl_nemotron_client IMPLEMENTATION.

  METHOD constructor.
    mo_client = NEW zcl_aicore_client(
      iv_deployment_id  = iv_deployment_id
      iv_destination    = iv_destination
      iv_oauth_profile  = iv_oauth_profile
      iv_resource_group = iv_resource_group ).
  ENDMETHOD.


  METHOD classify.
    DATA(lv_response) = mo_client->post(
      iv_path = '/v1/classify'
      iv_json = |\{"text":{ /ui2/cl_json=>serialize( data = iv_text ) }\}| ).
    /ui2/cl_json=>deserialize(
      EXPORTING json = lv_response
      CHANGING  data = rs_result ).
    IF rs_result-label IS INITIAL.
      RAISE EXCEPTION TYPE zcx_aicore
        EXPORTING iv_text = |Unexpected response from Nemotron: { lv_response }|.
    ENDIF.
  ENDMETHOD.


  METHOD chat.
    DATA ls_response TYPE ty_response.

    DATA(lv_messages) = ``.
    IF iv_system IS NOT INITIAL.
      lv_messages = |\{"role":"system","content":{ /ui2/cl_json=>serialize( data = iv_system ) }\},|.
    ENDIF.
    lv_messages = |{ lv_messages }\{"role":"user","content":{ /ui2/cl_json=>serialize( data = iv_prompt ) }\}|.

    DATA(lv_json) =
         |\{"model":"nemotron-bolt","messages":[{ lv_messages }]|
      && |,"max_tokens":{ iv_max_tokens },"temperature":1.0,"top_p":0.95|
      && |,"chat_template_kwargs":\{"enable_thinking":{ COND string( WHEN iv_thinking = abap_true THEN `true` ELSE `false` ) }\}\}|.

    DATA(lv_response) = mo_client->post( iv_path = '/v1/chat/completions' iv_json = lv_json ).

    /ui2/cl_json=>deserialize(
      EXPORTING json = lv_response
      CHANGING  data = ls_response ).

    READ TABLE ls_response-choices INDEX 1 INTO DATA(ls_choice).
    IF sy-subrc <> 0.
      RAISE EXCEPTION TYPE zcx_aicore
        EXPORTING iv_text = |Unexpected response from Nemotron: { lv_response }|.
    ENDIF.

    rs_answer = VALUE #( content           = ls_choice-message-content
                         reasoning_content = ls_choice-message-reasoning_content
                         finish_reason     = ls_choice-finish_reason ).
  ENDMETHOD.


  METHOD health.
    rv_json = mo_client->get( '/health' ).
  ENDMETHOD.

ENDCLASS.
