Function main

    Integer k, c, f, malas
    Integer cA(29), fA(29)      ' recorrido del huevo A (pasos 0 a 29)
    Integer cB(29), fB(29)      ' recorrido del huevo B (pasos 0 a 29)
    Real XC, YC, ZT, pasoX, pasoY, bordeX, bordeY
    Real OX, OY, LZ, ESPACIO
    Real Ucas(6, 5)             ' giro U de la herramienta en cada casilla
    Real dOff, phi, radio, ang, gam

    ' ---- Datos de la cubeta (300 x 250 mm, 6 x 5 huecos) ----
    XC = 150          ' Position X de la cubeta en el simulador (esquina)
    YC = 140          ' Position Y de la cubeta en el simulador (esquina)
    pasoX = 50        ' 300 mm / 6 huecos
    pasoY = 50        ' 250 mm / 5 huecos
    bordeX = 25       ' de la esquina al centro del primer hueco en X
    bordeY = 25       ' de la esquina al centro del primer hueco en Y

    ' ---- Datos de la herramienta (nuevo TCP) ----
    OX = 68.612       ' largo: del TCP viejo (eje del robot) al centro de la ventosa (mm)
    OY = 0
    LZ = 37.175       ' altura: del TCP viejo a la punta de la ventosa (mm)

    ' ---- Altura de trabajo ----
    ESPACIO = 70      ' espacio libre desde Z = 0 hasta los huevos (mm)
    ZT = -ESPACIO     ' la punta de la ventosa baja hasta Z = -70
    ' ---------------------------------------------------------

    Motor On
    Power High
    Accel 100, 100
    Speed 100
    Off 9                         ' arrancar con el vacio apagado

    ' Nuevo TCP en el centro de la ventosa
    TLSet 1, XY(OX, OY, -LZ, 0)
    Tool 1

    ' Centros de las casillas de tres esquinas de la cubeta
    ' Columnas avanzan hacia -X, filas avanzan hacia +Y
    P10 = XY(XC - bordeX, YC + bordeY, ZT, 0)                  ' casilla 1  (col 1, fila 1)
    P11 = XY(XC - bordeX - 5 * pasoX, YC + bordeY, ZT, 0)      ' casilla 6  (col 6, fila 1)
    P12 = XY(XC - bordeX, YC + bordeY + 4 * pasoY, ZT, 0)      ' casilla 25 (col 1, fila 5)
    Pallet 2, P10, P11, P12, 6, 5

    ' Giro U de la herramienta para cada casilla.
    ' La ventosa esta corrida del eje del robot, asi que con U fijo
    ' algunas casillas dejan el eje fuera de alcance. Se gira la
    ' herramienta para que el eje del robot quede a la misma distancia
    ' de la base que la casilla (siempre dentro del area de trabajo).
    dOff = Sqr(OX * OX + OY * OY)
    phi = Atan2(OY, OX)
    malas = 0
    For f = 1 To 5
        For c = 1 To 6
            P20 = Pallet(2, c, f)
            radio = Sqr(CX(P20) * CX(P20) + CY(P20) * CY(P20))
            ang = Atan2(CY(P20), CX(P20))
            gam = Acos(dOff / (2 * radio))
            ' Primera opcion de giro
            Ucas(c, f) = RadToDeg(ang + gam - phi)
            If Ucas(c, f) > 180 Then Ucas(c, f) = Ucas(c, f) - 360
            If Ucas(c, f) < -180 Then Ucas(c, f) = Ucas(c, f) + 360
            If Not TargetOK(XY(CX(P20), CY(P20), CZ(P20), Ucas(c, f))) Then
                ' Segunda opcion: girar hacia el otro lado
                Ucas(c, f) = RadToDeg(ang - gam - phi)
                If Ucas(c, f) > 180 Then Ucas(c, f) = Ucas(c, f) - 360
                If Ucas(c, f) < -180 Then Ucas(c, f) = Ucas(c, f) + 360
                If Not TargetOK(XY(CX(P20), CY(P20), CZ(P20), Ucas(c, f))) Then
                    Print "Fuera de alcance: columna ", c, " fila ", f
                    malas = malas + 1
                EndIf
            EndIf
        Next
    Next
    If malas > 0 Then
        Print "Hay ", malas, " casillas fuera de alcance."
        Quit All
    EndIf

    ' Recorrido de caballo del huevo A (columna, fila)
    cA(0) = 1
    fA(0) = 1
    cA(1) = 2
    fA(1) = 3
    cA(2) = 1
    fA(2) = 5
    cA(3) = 3
    fA(3) = 4
    cA(4) = 5
    fA(4) = 5
    cA(5) = 6
    fA(5) = 3
    cA(6) = 5
    fA(6) = 1
    cA(7) = 3
    fA(7) = 2
    cA(8) = 1
    fA(8) = 3
    cA(9) = 2
    fA(9) = 5
    cA(10) = 4
    fA(10) = 4
    cA(11) = 6
    fA(11) = 5
    cA(12) = 5
    fA(12) = 3
    cA(13) = 6
    fA(13) = 1
    cA(14) = 4
    fA(14) = 2
    cA(15) = 2
    fA(15) = 1
    cA(16) = 3
    fA(16) = 3
    cA(17) = 4
    fA(17) = 5
    cA(18) = 6
    fA(18) = 4
    cA(19) = 5
    fA(19) = 2
    cA(20) = 3
    fA(20) = 1
    cA(21) = 1
    fA(21) = 2
    cA(22) = 2
    fA(22) = 4
    cA(23) = 4
    fA(23) = 3
    cA(24) = 3
    fA(24) = 5
    cA(25) = 5
    fA(25) = 4
    cA(26) = 6
    fA(26) = 2
    cA(27) = 4
    fA(27) = 1
    cA(28) = 2
    fA(28) = 2
    cA(29) = 1
    fA(29) = 4

    ' Recorrido del huevo B = recorrido de A girado 180 grados
    For k = 0 To 29
        cB(k) = 7 - cA(k)
        fB(k) = 6 - fA(k)
    Next

    Home

    ' 29 saltos por huevo, alternando A y B
    For k = 1 To 29
        ' ---------- Huevo A ----------
        P21 = Pallet(2, cA(k - 1), fA(k - 1))
        P21 = XY(CX(P21), CY(P21), CZ(P21), Ucas(cA(k - 1), fA(k - 1)))
        Jump P21                               ' recoger
        On 9                                   ' DO_09: encender vacio
        Wait 0.3
        P21 = Pallet(2, cA(k), fA(k))
        P21 = XY(CX(P21), CY(P21), CZ(P21), Ucas(cA(k), fA(k)))
        Jump P21                               ' dejar
        Off 9                                  ' DO_09: soltar
        Wait 0.3                               ' tiempo para que se libere

        ' ---------- Huevo B ----------
        P21 = Pallet(2, cB(k - 1), fB(k - 1))
        P21 = XY(CX(P21), CY(P21), CZ(P21), Ucas(cB(k - 1), fB(k - 1)))
        Jump P21                               ' recoger
        On 9                                   ' DO_09: encender vacio
        Wait 0.3
        P21 = Pallet(2, cB(k), fB(k))
        P21 = XY(CX(P21), CY(P21), CZ(P21), Ucas(cB(k), fB(k)))
        Jump P21                               ' dejar
        Off 9                                  ' DO_09: soltar
        Wait 0.3                               ' tiempo para que se libere
    Next

    Home
Fend
