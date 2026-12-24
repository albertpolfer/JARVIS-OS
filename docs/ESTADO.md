# Estado

Versión 2.1.2, a 24/12/2026. PC de casa: Windows 11, i5-12400F, 32 GB, GTX 1660 Ti.

## Probado en ese PC

- **Todas las pruebas automáticas**, en una copia aparte.
- **«Deja de escuchar»** y sus variantes, con voces de prueba a volumen normal, bajo y muy bajo.
- **Voz natural:** volumen de cada frase, tiempo hasta el primer sonido y palabras que se entienden mal.
- **Conversaciones completas con Claude real y voces de prueba**, sin micrófono: entiende, dibuja lo que se le pide y se apaga con «deja de escuchar». Empieza a contestar en unos 2 segundos.
- **Volver a la versión anterior** y subir otra vez, en una copia con todos los datos.
- **Memoria por significado** y arranque sin conexión una vez descargados los modelos.
- **Panel:** 60 imágenes por segundo a 1920×1080. Minimizado casi no gasta.
- **De la 2.0:** conversación con Claude real, tres trabajos a la vez, recordar tras reiniciar, ventana flotante sin marco y transparente.

## Probado solo en un navegador, simulado o con pruebas automáticas

- El micrófono del navegador con una voz grabada: atiende y, con «deja de escuchar», se cierra.
- El móvil: pantallas, aviso de «no llego al PC» y mensajes que esperan y se entregan al volver.
- Las notas de MegaMind en la pantalla Memoria: mapa, búsqueda y lectura, con una copia de las 155 notas.
- El reintento cuando Claude Code tarda en arrancar.
- Iniciativa, uso de Claude, Misión y las órdenes a un especialista con `@`.
- Hacer caso solo a una voz, con nueve voces sintéticas en el PC: acepta siempre las frases largas de la aprendida y rechaza tres de cada cuatro ajenas. Las órdenes de menos de dos segundos pasan siempre, para no ignorar las tuyas. Falta probarlo con personas.

## Sin probar

- Tu voz en una conversación normal, el ruido de la sala y el eco de los altavoces.
- Arrastrar y estirar la ventana con el ratón, y los atajos Ctrl+Alt+J y Ctrl+Alt+K.
- iPhone real y Tailscale.
- Órdenes largas que manejen programas ajenos, correo o agenda con esta versión.

## Límites

- **Eco de los altavoces, simulado:** la ventana manda al servicio lo que suena por el altavoz y `eco.py` lo resta del micrófono. En el PC de casa, con eco de −35 a −10 dB frente a tu voz, falló en 1 de 30 respuestas (la 2.1.1, en 19 de 30). «No, mejor…» y «deja de escuchar» funcionan siempre; «espera» y «para, para» fallaron en 4 y 2 de 15, casi siempre en la primera respuesta. Si el altavoz suena tan fuerte como tú, a veces no oye que le cortas. El primer segundo tras arrancar aún está aprendiendo cómo suena la sala.
- **Micrófono de casa:** llega muy flojo aunque Windows lo tiene al máximo. JARVIS lo compensa, pero de cerca acierta más.
- **Con el micrófono apagado** no puede oír «vuelve a escuchar»: se enciende con el botón, con Ctrl+Alt+J o escribiéndole.
- **Volumen:** desde la segunda frase de cada respuesta varía menos de 1 dB. La primera, menos de 2 dB; con el procesador lleno se midió un caso de 5.
- **Voces:** están medidas, no escuchadas por una persona: cuál suena mejor lo dices tú en Ajustes > Voz.
- **Modelo local:** la conexión con LM Studio y Ollama está hecha, pero en ese PC no hay ningún modelo descargado.
- **Deshacer** cubre archivos. No deshace correos enviados, instalaciones ni ajustes de Windows.
- **Uso de Claude:** se cuentan los tokens; lo que queda del plan no lo dice Claude Code.
- **iPhone:** funciona como web por Tailscale. iOS no permite llamarlo por su nombre ni trabajar en segundo plano, y con el PC apagado no contesta.
- La base de datos no va cifrada y la aplicación no está firmada.

## Lo que queda, por orden

1. Una conversación de verdad con tu voz y los altavoces, y ajustar con lo que salga.
2. iPhone real con Tailscale: avisos, micrófono y vuelta de la suspensión.
3. Preparar mejor las reuniones: hoy avisa y saca los recuerdos relacionados; falta cruzarlo con correos y documentos.
4. Un modelo pequeño en el PC para cuando Claude no esté disponible.
5. App nativa de iPhone, si la web se queda corta.
6. Cifrar la base de datos y firmar la aplicación.
