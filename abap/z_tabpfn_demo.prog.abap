*&---------------------------------------------------------------------*
*& Report Z_TABPFN_DEMO
*& Calls the TabPFN deployment on SAP AI Core with a small sample:
*& learns "ok" vs "risk" from 8 example invoices and scores 2 new ones.
*&---------------------------------------------------------------------*
REPORT z_tabpfn_demo.

PARAMETERS:
  p_depl TYPE c LENGTH 64 LOWER CASE DEFAULT 'd0db504f5863aef1',   " TabPFN deployment ID (AI Launchpad)
  p_dest TYPE rfcdest DEFAULT 'ZAICORE_API',                   " SM59 destination
  p_prof TYPE c LENGTH 30 DEFAULT 'ZAICORE',             " OAuth 2.0 client profile
  p_rg   TYPE c LENGTH 64 LOWER CASE DEFAULT 'default',             " AI Core resource group
  p_hlth AS CHECKBOX DEFAULT abap_false.                       " only call /v1/health

START-OF-SELECTION.
  TRY.
      DATA(lo_tabpfn) = NEW zcl_tabpfn_client(
        iv_deployment_id  = CONV #( p_depl )
        iv_destination    = p_dest
        iv_oauth_profile  = CONV #( p_prof )
        iv_resource_group = CONV #( p_rg ) ).

      IF p_hlth = abap_true.
        cl_demo_output=>display( lo_tabpfn->health( ) ).
        RETURN.
      ENDIF.

      " Example rows: amount, region, days late  ->  label
      DATA(lt_train) = VALUE zcl_tabpfn_client=>ty_rows(
        ( VALUE #( ( `100` )  ( `EU` )  ( `0` ) ) )
        ( VALUE #( ( `5000` ) ( `US` )  ( `30` ) ) )
        ( VALUE #( ( `120` )  ( `EU` )  ( `2` ) ) )
        ( VALUE #( ( `7000` ) ( `US` )  ( `45` ) ) )
        ( VALUE #( ( `90` )   ( `APJ` ) ( `1` ) ) )
        ( VALUE #( ( `6500` ) ( `APJ` ) ( `60` ) ) )
        ( VALUE #( ( `150` )  ( `EU` )  ( `0` ) ) )
        ( VALUE #( ( `8000` ) ( `US` )  ( `50` ) ) ) ).
      DATA(lt_labels) = VALUE string_table(
        ( `ok` ) ( `risk` ) ( `ok` ) ( `risk` ) ( `ok` ) ( `risk` ) ( `ok` ) ( `risk` ) ).

      " Rows to score
      DATA(lt_new) = VALUE zcl_tabpfn_client=>ty_rows(
        ( VALUE #( ( `110` )  ( `EU` ) ( `1` ) ) )
        ( VALUE #( ( `7200` ) ( `US` ) ( `40` ) ) ) ).

      DATA(ls_result) = lo_tabpfn->predict(
        iv_task       = zcl_tabpfn_client=>c_task_classification
        it_columns    = VALUE #( ( `amount` ) ( `region` ) ( `days_late` ) )
        it_train_rows = lt_train
        it_train_y    = lt_labels
        it_rows       = lt_new ).

      " Show input + prediction + probability of the predicted class
      TYPES: BEGIN OF ty_out,
               amount      TYPE string,
               region      TYPE string,
               days_late   TYPE string,
               prediction  TYPE string,
               probability TYPE string,
             END OF ty_out.
      DATA lt_out TYPE STANDARD TABLE OF ty_out WITH EMPTY KEY.

      LOOP AT lt_new INTO DATA(lt_row).
        DATA(lv_idx) = sy-tabix.
        DATA(lv_pred) = ls_result-predictions[ lv_idx ].
        DATA(lv_prob) = ``.
        READ TABLE ls_result-classes WITH KEY table_line = lv_pred TRANSPORTING NO FIELDS.
        IF sy-subrc = 0.
          DATA(lv_class_idx) = sy-tabix.
          lv_prob = VALUE #( ls_result-probabilities[ lv_idx ][ lv_class_idx ] OPTIONAL ).
        ENDIF.
        APPEND VALUE #( amount      = lt_row[ 1 ]
                        region      = lt_row[ 2 ]
                        days_late   = lt_row[ 3 ]
                        prediction  = lv_pred
                        probability = lv_prob ) TO lt_out.
      ENDLOOP.

      cl_demo_output=>display( lt_out ).

    CATCH zcx_aicore INTO DATA(lx).
      MESSAGE lx->get_text( ) TYPE 'I' DISPLAY LIKE 'E'.
  ENDTRY.
