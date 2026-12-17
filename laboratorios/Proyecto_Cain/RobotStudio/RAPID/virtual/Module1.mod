MODULE Module1
    TASK PERS wobjdata Workobject_2:=[FALSE,TRUE,"",[[-400,0,0],[1,0,0,0]],[[1180,-280,181.578],[0,0,1,0.00000091]]];
    TASK PERS wobjdata Workobject_5:=[FALSE,TRUE,"",[[0,0,0],[1,0,0,0]],[[-106.74,-622.16,-50],[0,0.707106781,0.707106781,0]]];
    CONST robtarget Target_int:=[[115.698402813,-487.519080069,395.445079274],[0.099500673,0.593472154,0.790311617,-0.115316808],[-1,-1,0,0],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    CONST robtarget Target_Acople:=[[48.62,65,0],[1,0,0,0],[-2,-1,0,1],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    CONST robtarget Target_Codo:=[[46.52,210.078,0],[1,0,0,0],[-1,0,-1,1],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    CONST robtarget Target_T:=[[42.05,116.315,0],[1,0,0,0],[-1,0,-1,1],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    CONST robtarget Target_int_b:=[[597.605458978,0,296.832043313],[0.052335956,0,0.998629535,0],[0,0,0,0],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    CONST robtarget Target_Acople_b:=[[98.08,452.232999999,0.000823064],[1,0.00000091,0,0],[0,0,0,0],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    CONST robtarget Target_Codo_b:=[[98.08,272.233,0.000495464],[1,0.00000091,0,0],[0,0,0,0],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    CONST robtarget Target_T_b:=[[98.08,92.233,0.000167864],[1,0.00000091,0,0],[0,0,0,0],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    CONST robtarget Target_Home:=[[524,0,350],[0.258819045,0,0.965925826,0],[0,0,0,0],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    PERS tooldata Gripper_Cain_1:=[TRUE,[[79.269,0,182.299],[0.965925826,0,0.258819045,0]],[1,[0,27.627,84.532],[1,0,0,0],0,0,0]];

    CONST num Altura_Acople := 12.88;
    CONST num Altura_Codo := 13.92;
    CONST num Altura_T := 14.50;
    CONST num Tiempo_Gripper := 3;
    CONST num Altura_Aprox := 80;
    
    !!Variables de comunicacion_____________________________________________________________________________
    PERS num Pos_X := 0;
    PERS num Pos_Y := 0;
    PERS num Angulo := 0;
    PERS num Tipo_Pieza := 0;
    PERS bool Ocupado := FALSE;
    !! Variable Test
    PERS num Prueba_Com := 0;
    ! Variante para una copia del controlador virtual. Un solo cliente HMI.
    PERS num HMI_Id := 0;
    PERS num HMI_Fin := 0;
    PERS bool HMI_Listo := FALSE;
    PERS bool HMI_HomeOK := FALSE;
    VAR jointtarget FinRecogida;
    PERS bool HMI_Recuperable := FALSE;
    PERS bool HMI_Rearmar := FALSE;
    PERS bool HMI_Rechazo := FALSE;
    VAR robtarget HMI_Target;
    VAR num HMI_Actual;

    ! Solo para la copia virtual, con la HMI desconectada y la tarea parada.
    ! Ejecutar esta rutina directamente tras comprobar que no hubo movimiento.
    PROC DescartarOrdenVirtual()
        IF Ocupado OR HMI_Listo THEN
            TPWrite "Cancelacion bloqueada. Revisar estado";
            RETURN;
        ENDIF
        IF HMI_Id = HMI_Fin THEN
            TPWrite "Sin orden pendiente";
            RETURN;
        ENDIF
        HMI_Id := HMI_Fin;
        TPWrite "Orden descartada. Volver a main";
    ENDPROC

    FUNC bool CoincidePostura(jointtarget referencia)
        VAR jointtarget actual;
        actual := CJointT();
        IF Abs(actual.robax.rax_1 - referencia.robax.rax_1) > 0.1 THEN
            RETURN FALSE;
        ENDIF
        IF Abs(actual.robax.rax_2 - referencia.robax.rax_2) > 0.1 THEN
            RETURN FALSE;
        ENDIF
        IF Abs(actual.robax.rax_3 - referencia.robax.rax_3) > 0.1 THEN
            RETURN FALSE;
        ENDIF
        IF Abs(actual.robax.rax_4 - referencia.robax.rax_4) > 0.1 THEN
            RETURN FALSE;
        ENDIF
        IF Abs(actual.robax.rax_5 - referencia.robax.rax_5) > 0.1 THEN
            RETURN FALSE;
        ENDIF
        IF Abs(actual.robax.rax_6 - referencia.robax.rax_6) > 0.1 THEN
            RETURN FALSE;
        ENDIF
        RETURN TRUE;
    ENDFUNC

    FUNC bool EnPunto(robtarget punto)
        VAR jointtarget refEjes;
        refEjes := CalcJointT(punto,Gripper_Cain_1\WObj:=wobj0);
        RETURN CoincidePostura(refEjes);
    ERROR
        TPWrite "EnPunto: error RAPID "\Num:=ERRNO;
        RETURN FALSE;
    ENDFUNC

    FUNC bool OrigenConocido()
        IF DOutput(BWD_Conveyor) = 1 OR DOutput(DO_01) = 1 THEN
            RETURN FALSE;
        ENDIF
        RETURN EnPunto(Target_int) OR EnPunto(Target_int_b) OR EnPunto(Target_Home);
    ENDFUNC

    FUNC bool PuedeVolverHome()
        IF NOT HMI_HomeOK THEN
            RETURN FALSE;
        ENDIF
        IF DOutput(DO_01) = 1 THEN
            RETURN FALSE;
        ENDIF
        RETURN CoincidePostura(FinRecogida);
    ENDFUNC

    FUNC bool HayAlcance(num altura)
        VAR jointtarget ejes;
        ejes := CalcJointT(Offs(HMI_Target,0,0,-altura-Altura_Aprox),Gripper_Cain_1\WObj:=Workobject_5);
        ejes := CalcJointT(Offs(HMI_Target,0,0,-altura),Gripper_Cain_1\WObj:=Workobject_5);
        RETURN TRUE;
    ERROR
        TPWrite "HayAlcance: error RAPID "\Num:=ERRNO;
        RETURN FALSE;
    ENDFUNC

    PROC main()
        HMI_HomeOK := FALSE;
        HMI_Listo := FALSE;
        HMI_Recuperable := FALSE;
        HMI_Rearmar := FALSE;
        IF Ocupado OR HMI_Id <> HMI_Fin THEN
            ! Solo desde main reiniciado, nunca mientras se ejecuta una ruta.
            WaitRob \InPos;
            IF NOT OrigenConocido() THEN
                TPWrite "Revisar postura y salidas localmente";
                RETURN;
            ENDIF
            HMI_Actual := HMI_Id;
            HMI_Recuperable := TRUE;
            TPWrite "Orden interrumpida. Restablecer en HMI";
            WaitUntil HMI_Rearmar;
            HMI_Recuperable := FALSE;
            HMI_Rearmar := FALSE;
            IF (HMI_Id <> HMI_Actual) OR (OrigenConocido() = FALSE) THEN
                TPWrite "Cambio de postura u orden. Revisar";
                RETURN;
            ENDIF
            HMI_Rechazo := TRUE;
            HMI_Fin := HMI_Actual;
            Ocupado := FALSE;
        ENDIF
        IF OrigenConocido() THEN
            FinRecogida := CJointT();
            HMI_HomeOK := TRUE;
        ENDIF
        WHILE TRUE DO
            ! Una nueva orden HMI inicia exactamente una recogida.
            IF HMI_Id <> HMI_Fin THEN
                TPWrite "Orden fuera de ventana. Revisar HMI";
                RETURN;
            ENDIF
            HMI_Listo := TRUE;
            WaitUntil HMI_Id <> HMI_Fin;
            HMI_Listo := FALSE;
            IF (DOutput(BWD_Conveyor) = 1) OR Ocupado THEN
                TPWrite "Banda habilitada o robot ocupado. Revisar orden";
                RETURN;
            ENDIF
            Ocupado := TRUE;
            HMI_Actual := HMI_Id;
            HMI_Rechazo := FALSE;
            TPWrite "Orden aceptada por RAPID";
            IF Tipo_Pieza = 3 THEN
                IF NOT PuedeVolverHome() THEN
                    HMI_HomeOK := FALSE;
                    TPWrite "Home rechazado. Revisar postura y orden";
                    RETURN;
                ENDIF
                HMI_HomeOK := FALSE;
                MoveJ Target_Home,v50,fine,Gripper_Cain_1\WObj:=wobj0;
            ELSE
                HMI_Ciclo;
                IF NOT HMI_Rechazo THEN
                    WaitRob \InPos;
                    FinRecogida := CJointT();
                    HMI_HomeOK := TRUE;
                ENDIF
            ENDIF
            HMI_Fin := HMI_Actual;
            Ocupado := FALSE;
        ENDWHILE
    ENDPROC

    PROC HMI_Ciclo()
        VAR num clase;
        VAR num altura;
        clase := Tipo_Pieza;
        TEST clase
        CASE 0:
            HMI_Target := Target_T;
            altura := Altura_T;
        CASE 1:
            HMI_Target := Target_Acople;
            altura := Altura_Acople;
        CASE 2:
            HMI_Target := Target_Codo;
            altura := Altura_Codo;
        DEFAULT:
            TPWrite "Tipo de pieza invalido";
            Stop;
            EXIT;
        ENDTEST
        ! Python ya entrega coordenadas locales de Workobject_5 en mm.
        HMI_Target.trans.x := Pos_X;
        HMI_Target.trans.y := Pos_Y;
        IF NOT HayAlcance(altura) THEN
            HMI_Rechazo := TRUE;
            TPWrite "No se pudo validar alcance. Sin movimiento";
            RETURN;
        ENDIF
        HMI_HomeOK := FALSE;
        RESET DO_01;
        WaitTime 1;
        Path_Home;
        TEST clase
        CASE 0:
            Path_Move_T;
        CASE 1:
            Path_Move_Acople;
        CASE 2:
            Path_Move_Codo;
        ENDTEST
    ENDPROC

    PROC Path_Move_T()
        
        RESET DO_01;
        Path_Int;
        
        Path_int_T;
        Path_T;

        SET DO_01;
        WaitTime 3;
        
        Path_int_T;
        Path_Int;
        Path_Int_b;
        Path_T_b;
        
        RESET DO_01;
        WaitTime 3;
        
        Path_Fin_Descarga;
    ENDPROC   

    PROC Path_Move_Codo()
        RESET DO_01;
        Path_Int;
        
        Path_int_Codo;
        Path_Codo;

        SET DO_01;
        WaitTime 3;
        
        Path_int_Codo;
        Path_Int;
        Path_Int_b;
        Path_Codo_b;
        
        RESET DO_01;
        WaitTime 3;
        
        Path_Fin_Descarga;
    ENDPROC  
    
    PROC Path_Move_Acople()
        RESET DO_01;
        Path_Int;
        
        Path_int_Acople;
        Path_Acople;

        SET DO_01;
        WaitTime 3;
        
        Path_int_Acople;
        Path_Int;
        Path_Int_b;
        Path_Acople_b;
        
        RESET DO_01;
        WaitTime 3;
        
        Path_Fin_Descarga;
    ENDPROC 
    
    !! Movimientos a aprtir de la base_______________________________________________________________________________-
    PROC Path_Fin_Descarga()
        MoveJ Target_int_b,v100,fine,Gripper_Cain_1\WObj:=wobj0;
    ENDPROC

    PROC Path_Home()
        MoveJ Target_Home,v100,z1,Gripper_Cain_1\WObj:=wobj0;
    ENDPROC
    
    PROC Path_Int_b()
        MoveJ Target_int_b,v100,z1,Gripper_Cain_1\WObj:=wobj0;
    ENDPROC
    
    PROC Path_Int()
        MoveJ Target_int,v100,z1,Gripper_Cain_1\WObj:=wobj0;
    ENDPROC
    !! Movimientos relacioandos al acople____________________________________________________________________________
    PROC Path_int_Acople()
        MoveJ Offs(HMI_Target,0,0,-Altura_Acople-Altura_Aprox),v100,z1,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_Acople()
        MoveJ Offs(HMI_Target,0,0,-Altura_Acople),
              v100,fine,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_Acople_b()
        MoveJ Target_Acople_b,v100,z1,Gripper_Cain_1\WObj:=Workobject_2;
    ENDPROC
    
 !! Movimientos relacioandos al Codo_________________________________________________________________________________
 
    PROC Path_int_Codo()
        MoveJ Offs(HMI_Target,0,0,-Altura_Codo-Altura_Aprox),v100,z1,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_Codo()
        MoveJ Offs(HMI_Target,0,0,-Altura_Codo),
              v100,fine,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_Codo_b()
        MoveJ Target_Codo_b,v100,z1,Gripper_Cain_1\WObj:=Workobject_2;
    ENDPROC
 !! Movimientos relacioandos a la T________________________________________________________________________________-
    PROC Path_int_T()
        MoveJ Offs(HMI_Target,0,0,-Altura_T-Altura_Aprox),v100,z1,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_T()
        MoveJ Offs(HMI_Target,0,0,-Altura_T),v100,fine,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC

    PROC Path_T_b()
        MoveJ Target_T_b,v100,z1,Gripper_Cain_1\WObj:=Workobject_2;
    ENDPROC

ENDMODULE
