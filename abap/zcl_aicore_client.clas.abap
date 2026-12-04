"! Calls one SAP AI Core deployment over HTTPS.
"! Connection: SM59 destination (host of the AI Core API) + OAuth 2.0 client
"! (OA2C_CONFIG, client-credentials grant) holding the service key's clientid/secret.
"! No secrets live in this code.
CLASS zcl_aicore_client DEFINITION
  PUBLIC
  FINAL
  CREATE PUBLIC.

  PUBLIC SECTION.
    CONSTANTS:
      c_default_destination    TYPE rfcdest VALUE 'ZAICORE_API',
      c_default_oauth_profile  TYPE string  VALUE 'ZAICORE',
      c_default_resource_group TYPE string  VALUE 'default'.

    METHODS constructor
      IMPORTING
        iv_deployment_id  TYPE string
        iv_destination    TYPE rfcdest DEFAULT c_default_destination
        iv_oauth_profile  TYPE string  DEFAULT c_default_oauth_profile
        iv_resource_group TYPE string  DEFAULT c_default_resource_group
        iv_timeout_sec    TYPE i       DEFAULT 300.

    "! POST JSON to <deployment URL><iv_path>, e.g. iv_path = '/v1/predict'. Returns the response body.
    METHODS post
      IMPORTING
        iv_path        TYPE string
        iv_json        TYPE string
      RETURNING
        VALUE(rv_json) TYPE string
      RAISING
        zcx_aicore.

    "! GET <deployment URL><iv_path>, e.g. iv_path = '/v1/health'.
    METHODS get
      IMPORTING
        iv_path        TYPE string
      RETURNING
        VALUE(rv_body) TYPE string
      RAISING
        zcx_aicore.

  PRIVATE SECTION.
    DATA mv_deployment_id  TYPE string.
    DATA mv_destination    TYPE rfcdest.
    DATA mv_oauth_profile  TYPE string.
    DATA mv_resource_group TYPE string.
    DATA mv_timeout        TYPE i.

    METHODS call
      IMPORTING
        iv_method      TYPE string
        iv_path        TYPE string
        iv_json        TYPE string OPTIONAL
      RETURNING
        VALUE(rv_body) TYPE string
      RAISING
        zcx_aicore.

    METHODS set_oauth_token
      IMPORTING
        io_http TYPE REF TO if_http_client
      RAISING
        zcx_aicore.
ENDCLASS.


CLASS zcl_aicore_client IMPLEMENTATION.

  METHOD constructor.
    mv_deployment_id  = iv_deployment_id.
    mv_destination    = iv_destination.
    mv_oauth_profile  = iv_oauth_profile.
    mv_resource_group = iv_resource_group.
    mv_timeout        = iv_timeout_sec.
  ENDMETHOD.


  METHOD post.
    rv_json = call( iv_method = 'POST' iv_path = iv_path iv_json = iv_json ).
  ENDMETHOD.


  METHOD get.
    rv_body = call( iv_method = 'GET' iv_path = iv_path ).
  ENDMETHOD.


  METHOD call.
    DATA lo_http   TYPE REF TO if_http_client.
    DATA lv_code   TYPE i.
    DATA lv_reason TYPE string.
    DATA lv_errmsg TYPE string.

    cl_http_client=>create_by_destination(
      EXPORTING
        destination              = mv_destination
      IMPORTING
        client                   = lo_http
      EXCEPTIONS
        argument_not_found       = 1
        destination_not_found    = 2
        destination_no_authority = 3
        plugin_not_active        = 4
        internal_error           = 5
        OTHERS                   = 6 ).
    IF sy-subrc <> 0.
      RAISE EXCEPTION TYPE zcx_aicore
        EXPORTING iv_text = |SM59 destination { mv_destination } could not be used (sy-subrc { sy-subrc })|.
    ENDIF.

    lo_http->propertytype_logon_popup = if_http_client=>co_disabled.

    cl_http_utility=>set_request_uri(
      request = lo_http->request
      uri     = |/v2/inference/deployments/{ mv_deployment_id }{ iv_path }| ).

    lo_http->request->set_method( iv_method ).
    lo_http->request->set_header_field( name = 'AI-Resource-Group' value = mv_resource_group ).
    lo_http->request->set_header_field( name = 'Accept'            value = 'application/json' ).
    IF iv_json IS NOT INITIAL.
      lo_http->request->set_content_type( 'application/json; charset=utf-8' ).
      lo_http->request->set_cdata( iv_json ).
    ENDIF.

    set_oauth_token( lo_http ).

    lo_http->send(
      EXPORTING
        timeout                    = mv_timeout
      EXCEPTIONS
        http_communication_failure = 1
        http_invalid_state         = 2
        http_processing_failed     = 3
        http_invalid_timeout       = 4
        OTHERS                     = 5 ).
    IF sy-subrc = 0.
      lo_http->receive(
        EXCEPTIONS
          http_communication_failure = 1
          http_invalid_state         = 2
          http_processing_failed     = 3
          OTHERS                     = 4 ).
    ENDIF.
    IF sy-subrc <> 0.
      lo_http->get_last_error( IMPORTING message = lv_errmsg ).
      lo_http->close( ).
      RAISE EXCEPTION TYPE zcx_aicore
        EXPORTING iv_text = |HTTP call to AI Core failed: { lv_errmsg }|.
    ENDIF.

    lo_http->response->get_status( IMPORTING code = lv_code reason = lv_reason ).
    rv_body = lo_http->response->get_cdata( ).
    lo_http->close( ).

    IF lv_code < 200 OR lv_code >= 300.
      RAISE EXCEPTION TYPE zcx_aicore
        EXPORTING
          iv_text        = |AI Core returned HTTP { lv_code } { lv_reason }: { substring( val = rv_body len = nmin( val1 = 500 val2 = strlen( rv_body ) ) ) }|
          iv_http_status = lv_code.
    ENDIF.
  ENDMETHOD.


  METHOD set_oauth_token.
    DATA lo_oauth TYPE REF TO if_oauth2_client.
    DATA lx_oa2c  TYPE REF TO cx_oa2c.

    TRY.
        lo_oauth = cl_oauth2_client=>create( i_profile = CONV #( mv_oauth_profile ) ).
      CATCH cx_oa2c INTO lx_oa2c.
        RAISE EXCEPTION TYPE zcx_aicore
          EXPORTING
            iv_text  = |OAuth profile { mv_oauth_profile } not usable (check OA2C_CONFIG and S_OA2C_USE): { lx_oa2c->get_text( ) }|
            previous = lx_oa2c.
    ENDTRY.

    " Reuse a cached token if there is one; otherwise fetch a new one (client-credentials grant).
    TRY.
        lo_oauth->set_token( io_http_client = io_http
                             i_param_kind   = if_oauth2_client=>c_param_kind_header_field ).
      CATCH cx_oa2c.
        TRY.
            lo_oauth->execute_cc_flow( ).
            lo_oauth->set_token( io_http_client = io_http
                                 i_param_kind   = if_oauth2_client=>c_param_kind_header_field ).
          CATCH cx_oa2c INTO lx_oa2c.
            RAISE EXCEPTION TYPE zcx_aicore
              EXPORTING
                iv_text  = |Could not get an AI Core token (check client ID/secret and token endpoint in OA2C_CONFIG): { lx_oa2c->get_text( ) }|
                previous = lx_oa2c.
        ENDTRY.
    ENDTRY.
  ENDMETHOD.

ENDCLASS.
