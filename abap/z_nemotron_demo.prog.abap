*&---------------------------------------------------------------------*
*& Report Z_NEMOTRON_DEMO
*& Sends one prompt to the Nemotron deployment on SAP AI Core.
*&---------------------------------------------------------------------*
REPORT z_nemotron_demo.

PARAMETERS:
  p_depl   TYPE c LENGTH 64 LOWER CASE OBLIGATORY,                  " Nemotron deployment ID (AI Launchpad)
  p_prompt TYPE c LENGTH 255 LOWER CASE
           DEFAULT 'Classify this support ticket as BILLING, SHIPPING or OTHER. Reply with one word. Ticket: My invoice total is wrong.',
  p_think  AS CHECKBOX DEFAULT abap_false,                     " let the model reason first
  p_dest   TYPE rfcdest DEFAULT 'ZAICORE_API',
  p_prof   TYPE c LENGTH 30 DEFAULT 'ZAICORE',
  p_rg     TYPE c LENGTH 64 LOWER CASE DEFAULT 'default',
  p_hlth   AS CHECKBOX DEFAULT abap_false.                     " only call /health

START-OF-SELECTION.
  TRY.
      DATA(lo_llm) = NEW zcl_nemotron_client(
        iv_deployment_id  = CONV #( p_depl )
        iv_destination    = p_dest
        iv_oauth_profile  = CONV #( p_prof )
        iv_resource_group = CONV #( p_rg ) ).

      IF p_hlth = abap_true.
        cl_demo_output=>display( lo_llm->health( ) ).
        RETURN.
      ENDIF.

      DATA(ls_answer) = lo_llm->chat(
        iv_prompt   = condense( CONV string( p_prompt ) )
        iv_thinking = p_think ).

      cl_demo_output=>new(
        )->write_text( |Answer:| )->write( ls_answer-content
        )->write_text( |Reasoning (only when thinking is on):| )->write( ls_answer-reasoning_content
        )->write_text( |Finish reason: { ls_answer-finish_reason }|
        )->display( ).

    CATCH zcx_aicore INTO DATA(lx).
      MESSAGE lx->get_text( ) TYPE 'I' DISPLAY LIKE 'E'.
  ENDTRY.
