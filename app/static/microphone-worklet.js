// Copia muestras del micrófono en el hilo de audio y las envía al hilo de la página.
class AcousticCapture extends AudioWorkletProcessor {
  // Inicializa los datos que cada instancia necesita conservar entre llamadas.
  constructor() {
    super();
    // Actualiza las muestras PCM para el siguiente paso.
    this.samples = new Float32Array(2048);
    // Actualiza el desplazamiento en muestras para el siguiente paso.
    this.offset = 0;
  }
  // Recibe un bloque de audio, deja la salida en silencio y agrupa las muestras para transmitirlas al hilo principal.
  process(inputs, outputs) {
    // Recorre el valor de «outputs» y procesa cada valor.
    for (const output of outputs) for (const channel of output) channel.fill(0);
    // Define el valor de «channel».
    const channel = inputs[0]?.[0];
    // Evalúa channel para decidir si entra en esta rama.
    if (channel) for (const sample of channel) {
      // Actualiza el resultado para el siguiente paso.
      this.samples[this.offset++] = sample;
      // Evalúa this.offset === this.samples.length para decidir si entra en esta rama.
      if (this.offset === this.samples.length) {
        // Ejecuta postMessage con los datos de este paso.
        this.port.postMessage(this.samples, [this.samples.buffer]);
        // Actualiza las muestras PCM para el siguiente paso.
        this.samples = new Float32Array(2048); this.offset = 0;
      }
    }
    // Devuelve el resultado a quien llamó esta operación.
    return true;
  }
}
// Ejecuta registerProcessor con los datos de este paso.
registerProcessor("acoustic-capture", AcousticCapture);
