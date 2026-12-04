*&---------------------------------------------------------------------*
*& Z_NEMOTRON_CUSTOMER_DEMO
*& Sends the same supplier note to two customers' own Nemotron deployments
*& on SAP AI Core and shows each customer's classification side by side.
*&---------------------------------------------------------------------*
REPORT z_nemotron_customer_demo.

PARAMETERS:
  p_rg_a  TYPE c LENGTH 40 LOWER CASE DEFAULT 'demo-cust-a',
  p_dep_a TYPE c LENGTH 40 LOWER CASE OBLIGATORY,
  p_rg_b  TYPE c LENGTH 40 LOWER CASE DEFAULT 'demo-cust-b',
  p_dep_b TYPE c LENGTH 40 LOWER CASE OBLIGATORY,
  p_text  TYPE c LENGTH 255 LOWER CASE
          DEFAULT 'To speed up the quote we will send your valve assembly drawings to our Singapore office.'.

TYPES:
  BEGIN OF ty_line,
    resource_group TYPE string,
    customer       TYPE string,
    label          TYPE string,
    request_id     TYPE string,
  END OF ty_line.

START-OF-SELECTION.
  DATA lt_out TYPE STANDARD TABLE OF ty_line WITH EMPTY KEY.
  DATA(lt_targets) = VALUE string_table( ( CONV string( p_rg_a ) ) ( CONV string( p_rg_b ) ) ).
  DATA(lt_deps)    = VALUE string_table( ( CONV string( p_dep_a ) ) ( CONV string( p_dep_b ) ) ).

  LOOP AT lt_targets INTO DATA(lv_rg).
    DATA(lv_dep) = lt_deps[ sy-tabix ].
    TRY.
        DATA(ls_result) = NEW zcl_nemotron_client( iv_deployment_id  = lv_dep
                                                   iv_resource_group = lv_rg )->classify( CONV #( p_text ) ).
        APPEND VALUE #( resource_group = lv_rg customer = ls_result-customer
                        label = ls_result-label request_id = ls_result-request_id ) TO lt_out.
      CATCH zcx_aicore INTO DATA(lx_error).
        APPEND VALUE #( resource_group = lv_rg label = |ERROR: { lx_error->get_text( ) }| ) TO lt_out.
    ENDTRY.
  ENDLOOP.

  cl_demo_output=>write( |Supplier note: { p_text }| ).
  cl_demo_output=>display( lt_out ).
