MODULE Module1
    TASK PERS wobjdata Workobject_2:=[FALSE,TRUE,"",[[-400,0,0],[1,0,0,0]],[[1180,-280,181.578],[0,0,1,0.00000091]]];
    TASK PERS wobjdata Workobject_5:=[FALSE,TRUE,"",[[0,0,0],[1,0,0,0]],[[-106.74,-622.16,-99.15],[0,0.707106781,0.707106781,0]]];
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
    PROC main()
        WHILE TRUE DO
            IF DI_01 = 1 THEN
                RESET DO_01;
                WaitTime 1;
                Path_Home;
                Path_Move_T;
                Path_Move_Codo;
                Path_Move_Acople;
            ENDIF
        ENDWHILE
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
        
        Path_Int_b;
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
        
        Path_Int_b;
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
        
        Path_Int_b;
    ENDPROC 
    
    !! Movimientos a aprtir de la base_______________________________________________________________________________-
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
        MoveJ Offs(Target_Acople,0,0,-Altura_Acople-Altura_Aprox),v100,z1,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_Acople()
        MoveJ Offs(Target_Acople,0,0,-Altura_Acople),
              v100,fine,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_Acople_b()
        MoveJ Target_Acople_b,v100,z1,Gripper_Cain_1\WObj:=Workobject_2;
    ENDPROC
    
 !! Movimientos relacioandos al Codo_________________________________________________________________________________
 
    PROC Path_int_Codo()
        MoveJ Offs(Target_Codo,0,0,-Altura_Codo-Altura_Aprox),v100,z1,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_Codo()
        MoveJ Offs(Target_Codo,0,0,-Altura_Codo),
              v100,fine,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_Codo_b()
        MoveJ Target_Codo_b,v100,z1,Gripper_Cain_1\WObj:=Workobject_2;
    ENDPROC
 !! Movimientos relacioandos a la T________________________________________________________________________________-
    PROC Path_int_T()
        MoveJ Offs(Target_T,0,0,-Altura_T-Altura_Aprox),v100,z1,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC
    
    PROC Path_T()
        MoveJ Offs(Target_T,0,0,-Altura_T),v100,fine,Gripper_Cain_1\WObj:=Workobject_5;
    ENDPROC

    PROC Path_T_b()
        MoveJ Target_T_b,v100,z1,Gripper_Cain_1\WObj:=Workobject_2;
    ENDPROC

ENDMODULE
