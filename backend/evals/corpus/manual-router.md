# Manual del router Nubia R3

## 1. Contenido de la caja

La caja incluye el router, un adaptador de corriente de 12 V y 1,5 A, un cable de red de un metro y una tarjeta con la clave de fábrica. Guarda la tarjeta: la clave impresa es la única que funciona después de un restablecimiento completo.

## 2. Instalación

### 2.1 Dónde colocarlo

Coloca el aparato en un lugar alto y despejado, lejos de microondas y de peceras. Las paredes de ladrillo macizo reducen el alcance a la mitad. No lo encierres en un mueble: la temperatura máxima de funcionamiento es de 40 °C.

### 2.2 Primera conexión

1. Conecta el cable de red entre el puerto WAN (azul) y el módem de tu operador.
2. Enchufa el adaptador y espera noventa segundos, hasta que la luz central deje de parpadear.
3. Desde el móvil o el ordenador, únete a la red «Nubia-Setup».
4. Abre http://192.168.77.1 y sigue el asistente. El usuario inicial es «admin» y la contraseña es la de la tarjeta.

## 3. Luces

| Luz | Color | Qué significa |
|---|---|---|
| Central | Blanco fijo | Todo funciona |
| Central | Ámbar intermitente | Está arrancando o actualizándose |
| Central | Rojo fijo | No hay conexión con el operador |
| WPS | Azul intermitente | Esperando a que otro equipo se empareje |

Mientras la luz está en ámbar no desconectes la corriente: una actualización interrumpida deja el equipo inservible.

## 4. Códigos de error

- **E-11**: el operador no entrega dirección IP. Reinicia el módem y espera cinco minutos.
- **E-17**: la clave wifi tiene menos de doce caracteres. Escribe una más larga en Ajustes › Red.
- **E-23**: hay otro equipo con la misma dirección. Cambia el rango en Ajustes › Avanzado.
- **E-42**: el firmware está dañado. Hay que recuperarlo por cable, con el procedimiento del apartado 6.

## 5. Red de invitados

La red de invitados da internet sin acceso a tus equipos. Se activa en Ajustes › Invitados y se apaga sola a las ocho horas, salvo que marques «Mantener siempre». Admite como mucho dieciséis dispositivos a la vez y limita cada uno a 20 Mbps.

## 6. Recuperar el firmware

Descarga el archivo desde la página de soporte en un ordenador conectado por cable al puerto LAN 1. Con el router apagado, mantén pulsado el botón Reset, enchúfalo y no sueltes el botón hasta que la luz WPS se encienda en rojo. Abre entonces http://192.168.77.1/rescue y sube el archivo. El proceso dura unos cuatro minutos.

## 7. Restablecer la configuración

Con el equipo encendido, mantén pulsado Reset durante diez segundos. Se borran la red, las contraseñas y la lista de dispositivos bloqueados. Las estadísticas de consumo se conservan.

## 8. Garantía

La garantía cubre defectos de fabricación durante treinta y seis meses desde la compra. No cubre daños por agua, por sobretensión ni por usar un adaptador distinto del original. Para tramitarla hace falta la factura y el número de serie, que está en la base.
