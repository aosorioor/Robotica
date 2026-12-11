MODULE CanastaPVC
    !=====================================================================
    ! Pick & place de 3 accesorios de PVC a los 3 compartimientos de
    ! una canasta. Una rutina por compartimiento:
    !   rCompartimiento1 : pieza 1 -> compartimiento 1
    !   rCompartimiento2 : pieza 2 -> compartimiento 2
    !   rCompartimiento3 : pieza 3 -> compartimiento 3
    !
    ! Requiere las senales del gripper (las mismas de PickPlacePVC):
    !   doGripperCerrar, doGripperAbrir (DO)  diGripperCerrado (DI)
    ! Los valores de posiciones y workobjects son de EJEMPLO: se
    ! ajustan en RobotStudio (Sync to Station -> mover -> Sync to RAPID).
    !=====================================================================

    !--------------------------- HERRAMIENTA ----------------------------
    ! Usa los mismos datos del mecanismo del gripper (TCP en el centro
    ! del acople, entre las pinzas)
    PERS tooldata tGripper:=[TRUE,[[0,0,150],[1,0,0,0]],[1.2,[0,0,60],[1,0,0,0],0,0,0]];
    PERS loaddata loadPVC:=[0.02,[0,0,0],[1,0,0,0],0,0,0];

    !------------------------ OBJETOS DE TRABAJO ------------------------
    ! wobjMesa   : esquina de la zona donde estan las piezas
    ! wobjCanasta: esquina inferior de la canasta, X a lo largo de los
    !              3 compartimientos, Y a lo ancho, Z hacia arriba
    PERS wobjdata wobjMesa:=[FALSE,TRUE,"",[[450,-250,0],[1,0,0,0]],[[0,0,0],[1,0,0,0]]];
    PERS wobjdata wobjCanasta:=[FALSE,TRUE,"",[[450,150,0],[1,0,0,0]],[[0,0,0],[1,0,0,0]]];

    !----------------------------- POSICIONES ---------------------------
    ! Toma: TCP en el punto de agarre de cada pieza (en wobjMesa)
    CONST robtarget pTomar1:=[[0,0,15],[0,1,0,0],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];
    CONST robtarget pTomar2:=[[60,0,15],[0,1,0,0],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];
    CONST robtarget pTomar3:=[[120,0,15],[0,1,0,0],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];

    ! Entrega: TCP en el centro de cada compartimiento, a la altura a
    ! la que debe quedar la pieza apoyada en el fondo (en wobjCanasta)
    CONST robtarget pDejar1:=[[70,80,30],[0,1,0,0],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];
    CONST robtarget pDejar2:=[[200,80,30],[0,1,0,0],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];
    CONST robtarget pDejar3:=[[330,80,30],[0,1,0,0],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];

    CONST jointtarget jHome:=[[0,0,0,0,30,0],[9E9,9E9,9E9,9E9,9E9,9E9]];

    !----------------------------- PARAMETROS ---------------------------
    CONST num nAltAprox:=80;      ! mm de aproximacion a la pieza (en la direccion de las pinzas)
    CONST num nAltSegura:=200;    ! mm sobre el punto de toma/entrega para trasladarse:
                                  ! debe superar la altura de las paredes de la canasta
    CONST num nAltEntrada:=40;    ! mm sobre el punto de entrega donde empieza la bajada lenta
    CONST num nTiempoGripper:=0.5;
    CONST num nTimeoutGripper:=3;
    CONST bool bUsarSensores:=TRUE;   ! FALSE = solo espera tiempo

    CONST speeddata vRapida:=[800,500,5000,1000];
    CONST speeddata vAprox:=[200,500,5000,1000];
    CONST speeddata vFinal:=[40,100,5000,1000];

    VAR bool bTimeout;

    !=====================================================================
    PROC main()
        Inicializar;
        rCompartimiento1;
        rCompartimiento2;
        rCompartimiento3;
        MoveAbsJ jHome\NoEOffs,vRapida,fine,tGripper;
        TPWrite "Canasta completa: 3 piezas ubicadas.";
    ENDPROC

    !========================= RUTINA 1 ==================================
    PROC rCompartimiento1()
        TPWrite "Pieza 1 -> compartimiento 1";
        TomarPieza pTomar1;
        DejarPieza pDejar1;
    ENDPROC

    !========================= RUTINA 2 ==================================
    PROC rCompartimiento2()
        TPWrite "Pieza 2 -> compartimiento 2";
        TomarPieza pTomar2;
        DejarPieza pDejar2;
    ENDPROC

    !========================= RUTINA 3 ==================================
    PROC rCompartimiento3()
        TPWrite "Pieza 3 -> compartimiento 3";
        TomarPieza pTomar3;
        DejarPieza pDejar3;
    ENDPROC

    !=====================================================================
    PROC Inicializar()
        TPErase;
        AccSet 100,100;
        VelSet 100,2000;
        GripLoad load0;
        AbrirGripper;
        MoveAbsJ jHome\NoEOffs,vRapida,fine,tGripper;
    ENDPROC

    !=====================================================================
    PROC TomarPieza(robtarget pPieza)
        ! Llega alto sobre la pieza y entra en la direccion de las pinzas
        MoveJ Offs(pPieza,0,0,nAltSegura),vRapida,z50,tGripper\WObj:=wobjMesa;
        MoveJ RelTool(pPieza,0,0,-nAltAprox),vAprox,z20,tGripper\WObj:=wobjMesa;
        AbrirGripper;
        MoveL RelTool(pPieza,0,0,-20),vAprox,z5,tGripper\WObj:=wobjMesa;
        MoveL pPieza,vFinal,fine,tGripper\WObj:=wobjMesa;
        CerrarGripper;
        GripLoad loadPVC;
        ! Sube en vertical a la altura de traslado (por encima de la canasta)
        MoveL Offs(pPieza,0,0,nAltSegura),vAprox,z50,tGripper\WObj:=wobjMesa;
    ENDPROC

    !=====================================================================
    PROC DejarPieza(robtarget pComp)
        ! Se ubica sobre el compartimiento, por encima de las paredes
        MoveJ Offs(pComp,0,0,nAltSegura),vRapida,z50,tGripper\WObj:=wobjCanasta;
        ! Baja en vertical dentro del compartimiento
        MoveL Offs(pComp,0,0,nAltEntrada),vAprox,z5,tGripper\WObj:=wobjCanasta;
        MoveL pComp,vFinal,fine,tGripper\WObj:=wobjCanasta;
        AbrirGripper;
        GripLoad load0;
        ! Sale en vertical para no tocar las paredes
        MoveL Offs(pComp,0,0,nAltSegura),vAprox,z50,tGripper\WObj:=wobjCanasta;
    ENDPROC

    !=====================================================================
    PROC CerrarGripper()
        SetDO doGripperAbrir,0;
        SetDO doGripperCerrar,1;
        IF bUsarSensores THEN
            WaitDI diGripperCerrado,1\MaxTime:=nTimeoutGripper\TimeFlag:=bTimeout;
            IF bTimeout FallaCelda "El gripper no confirmo el cierre";
        ELSE
            WaitTime nTiempoGripper;
        ENDIF
    ENDPROC

    PROC AbrirGripper()
        SetDO doGripperCerrar,0;
        SetDO doGripperAbrir,1;
        IF bUsarSensores THEN
            WaitDI diGripperCerrado,0\MaxTime:=nTimeoutGripper\TimeFlag:=bTimeout;
            IF bTimeout FallaCelda "El gripper no confirmo la apertura";
        ELSE
            WaitTime nTiempoGripper;
        ENDIF
    ENDPROC

    PROC FallaCelda(string sMensaje)
        TPWrite "FALLA: "+sMensaje;
        Stop;
    ENDPROC
ENDMODULE
