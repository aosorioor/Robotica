MODULE VisionPrueba
    ! Usar en la misma tarea que Module1. Ejecutar SOLO Probar_Vision.
    ! Variables con prefijo V_ para evitar conflictos con Module1.
    PERS num V_Pos_X := 0;
    PERS num V_Pos_Y := 0;
    PERS num V_Angulo := 0;
    PERS num V_Tipo_Pieza := 0;
    PERS bool V_Ocupado := FALSE;
    PERS bool Nueva_Orden := FALSE;
    PERS bool Terminado := FALSE;
    PERS bool Aceptado := FALSE;
    PERS num Id_Orden := 0;
    PERS num Id_Respuesta := 0;
    PERS robtarget Objetivo_Prueba := [[0,0,0],[1,0,0,0],[0,0,0,0],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    PERS robtarget Aproximacion_Prueba := [[0,0,0],[1,0,0,0],[0,0,0,0],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];

    ! Referencias originales con orientacion identidad en Workobject_5.
    LOCAL FUNC robtarget Crear_Target(robtarget referencia, num altura)
        VAR robtarget punto;
        punto := referencia;
        punto.trans.x := V_Pos_X;
        punto.trans.y := V_Pos_Y;
        punto.rot := OrientZYX(V_Angulo,0,0);
        RETURN Offs(punto,0,0,-altura);
    ENDFUNC

    LOCAL PROC Calcular_Objetivo()
        TEST V_Tipo_Pieza
        CASE 0:
            Objetivo_Prueba := Crear_Target(Target_T,Altura_T);
        CASE 1:
            Objetivo_Prueba := Crear_Target(Target_Acople,Altura_Acople);
        CASE 2:
            Objetivo_Prueba := Crear_Target(Target_Codo,Altura_Codo);
        DEFAULT:
            RETURN;
        ENDTEST
        Aproximacion_Prueba := Offs(Objetivo_Prueba,0,0,-Altura_Aprox);
        Aceptado := TRUE;
    ENDPROC

    PROC Probar_Vision()
        WHILE TRUE DO
            WaitUntil Nueva_Orden;
            V_Ocupado := TRUE;
            Terminado := FALSE;
            Aceptado := FALSE;
            Calcular_Objetivo;
            Id_Respuesta := Id_Orden;
            Nueva_Orden := FALSE;
            V_Ocupado := FALSE;
            Terminado := TRUE;
        ENDWHILE
    ENDPROC
ENDMODULE
