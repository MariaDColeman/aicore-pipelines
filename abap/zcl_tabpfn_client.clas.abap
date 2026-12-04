"! Client for the TabPFN deployment on SAP AI Core (POST /v1/predict).
"! TabPFN learns from the labelled example rows sent with each call (no training step).
"! All cell values are passed as strings: numbers are recognised by the server,
"! everything else is treated as a category, and empty cells are sent as null.
CLASS zcl_tabpfn_client DEFINITION
  PUBLIC
  FINAL
  CREATE PUBLIC.

  PUBLIC SECTION.
    TYPES ty_row  TYPE string_table.
    TYPES ty_rows TYPE STANDARD TABLE OF ty_row WITH EMPTY KEY.
    TYPES ty_probability_rows TYPE STANDARD TABLE OF string_table WITH EMPTY KEY.

    TYPES:
      BEGIN OF ty_result,
        "! One predicted label (classification) or number as text (regression) per input row
        predictions   TYPE string_table,
        "! Classification only: the label order used in PROBABILITIES
        classes       TYPE string_table,
        "! Classification only: one row per input row, one probability per class
        probabilities TYPE ty_probability_rows,
      END OF ty_result.

    CONSTANTS:
      c_task_classification TYPE string VALUE 'classification',
      c_task_regression     TYPE string VALUE 'regression'.

    METHODS constructor
      IMPORTING
        iv_deployment_id  TYPE string
        iv_destination    TYPE rfcdest DEFAULT zcl_aicore_client=>c_default_destination
        iv_oauth_profile  TYPE string  DEFAULT zcl_aicore_client=>c_default_oauth_profile
        iv_resource_group TYPE string  DEFAULT zcl_aicore_client=>c_default_resource_group.

    "! @parameter it_columns     | Feature names (optional, same order as the cells in each row)
    "! @parameter it_train_rows  | Labelled example rows
    "! @parameter it_train_y     | Label (classification) or target value (regression) per example row
    "! @parameter it_rows        | Rows to predict
    METHODS predict
      IMPORTING
        iv_task          TYPE string DEFAULT c_task_classification
        it_columns       TYPE string_table OPTIONAL
        it_train_rows    TYPE ty_rows
        it_train_y       TYPE string_table
        it_rows          TYPE ty_rows
      RETURNING
        VALUE(rs_result) TYPE ty_result
      RAISING
        zcx_aicore.

    "! Customer-specific deployment (tabpfn-serving-customer): the labelled examples are the customer's
    "! stored history on AI Core, so only the rows to score are sent. Pass the customer's resource group
    "! to the constructor (iv_resource_group).
    "! @parameter it_columns | Feature names, same names as the columns of the customer's context.csv
    "! @parameter it_rows    | Rows to predict
    METHODS score
      IMPORTING
        it_columns       TYPE string_table
        it_rows          TYPE ty_rows
      RETURNING
        VALUE(rs_result) TYPE ty_result
      RAISING
        zcx_aicore.

    METHODS health
      RETURNING
        VALUE(rv_json) TYPE string
      RAISING
        zcx_aicore.

  PRIVATE SECTION.
    DATA mo_client TYPE REF TO zcl_aicore_client.

    METHODS send
      IMPORTING
        iv_json          TYPE string
        iv_expected_rows TYPE i
      RETURNING
        VALUE(rs_result) TYPE ty_result
      RAISING
        zcx_aicore.

    CLASS-METHODS json_string
      IMPORTING iv_value       TYPE string
      RETURNING VALUE(rv_json) TYPE string.

    CLASS-METHODS json_string_list
      IMPORTING it_values      TYPE string_table
      RETURNING VALUE(rv_json) TYPE string.

    CLASS-METHODS json_rows
      IMPORTING it_rows        TYPE ty_rows
      RETURNING VALUE(rv_json) TYPE string.
ENDCLASS.


CLASS zcl_tabpfn_client IMPLEMENTATION.

  METHOD constructor.
    mo_client = NEW zcl_aicore_client(
      iv_deployment_id  = iv_deployment_id
      iv_destination    = iv_destination
      iv_oauth_profile  = iv_oauth_profile
      iv_resource_group = iv_resource_group ).
  ENDMETHOD.


  METHOD predict.
    IF lines( it_train_rows ) <> lines( it_train_y ).
      RAISE EXCEPTION TYPE zcx_aicore
        EXPORTING iv_text = |{ lines( it_train_rows ) } example rows but { lines( it_train_y ) } labels|.
    ENDIF.

    DATA(lv_json) = |\{"task":{ json_string( iv_task ) }|.
    IF it_columns IS NOT INITIAL.
      lv_json = |{ lv_json },"columns":{ json_string_list( it_columns ) }|.
    ENDIF.
    lv_json = |{ lv_json },"train":\{"X":{ json_rows( it_train_rows ) },"y":{ json_string_list( it_train_y ) }\}|
           && |,"X":{ json_rows( it_rows ) }\}|.

    rs_result = send( iv_json = lv_json iv_expected_rows = lines( it_rows ) ).
  ENDMETHOD.


  METHOD score.
    rs_result = send(
      iv_json          = |\{"columns":{ json_string_list( it_columns ) },"X":{ json_rows( it_rows ) }\}|
      iv_expected_rows = lines( it_rows ) ).
  ENDMETHOD.


  METHOD send.
    DATA(lv_response) = mo_client->post( iv_path = '/v1/predict' iv_json = iv_json ).

    /ui2/cl_json=>deserialize(
      EXPORTING json = lv_response
      CHANGING  data = rs_result ).

    IF lines( rs_result-predictions ) <> iv_expected_rows.
      RAISE EXCEPTION TYPE zcx_aicore
        EXPORTING iv_text = |Unexpected response from TabPFN: { lv_response }|.
    ENDIF.
  ENDMETHOD.


  METHOD health.
    rv_json = mo_client->get( '/v1/health' ).
  ENDMETHOD.


  METHOD json_string.
    " /ui2/cl_json escapes quotes, backslashes and control characters and adds the surrounding quotes
    rv_json = /ui2/cl_json=>serialize( data = iv_value ).
  ENDMETHOD.


  METHOD json_string_list.
    DATA lt_parts TYPE string_table.
    LOOP AT it_values INTO DATA(lv_value).
      APPEND COND string( WHEN lv_value IS INITIAL THEN `null` ELSE json_string( lv_value ) ) TO lt_parts.
    ENDLOOP.
    rv_json = |[{ concat_lines_of( table = lt_parts sep = `,` ) }]|.
  ENDMETHOD.


  METHOD json_rows.
    DATA lt_parts TYPE string_table.
    LOOP AT it_rows INTO DATA(lt_row).
      APPEND json_string_list( lt_row ) TO lt_parts.
    ENDLOOP.
    rv_json = |[{ concat_lines_of( table = lt_parts sep = `,` ) }]|.
  ENDMETHOD.

ENDCLASS.
