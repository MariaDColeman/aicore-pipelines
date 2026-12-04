"! Error raised by the SAP AI Core client classes (HTTP, OAuth or JSON problems).
CLASS zcx_aicore DEFINITION
  PUBLIC
  INHERITING FROM cx_static_check
  FINAL
  CREATE PUBLIC.

  PUBLIC SECTION.
    DATA mv_text TYPE string READ-ONLY.
    DATA mv_http_status TYPE i READ-ONLY.

    METHODS constructor
      IMPORTING
        iv_text        TYPE string OPTIONAL
        iv_http_status TYPE i OPTIONAL
        previous       LIKE previous OPTIONAL.

    METHODS get_text REDEFINITION.
ENDCLASS.


CLASS zcx_aicore IMPLEMENTATION.

  METHOD constructor.
    super->constructor( previous = previous ).
    mv_text = iv_text.
    mv_http_status = iv_http_status.
  ENDMETHOD.

  METHOD get_text.
    result = mv_text.
    IF result IS INITIAL AND previous IS BOUND.
      result = previous->get_text( ).
    ENDIF.
  ENDMETHOD.

ENDCLASS.
