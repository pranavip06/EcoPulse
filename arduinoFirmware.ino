const int PH_PIN = A0;
const int LED_PIN = 7;
const int SAMPLES = 10;

void setup() {
  Serial.begin(9600);

  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
}

int readAveragedSensor() {
  long total = 0;

  for (int i = 0; i < SAMPLES; i++) {
    total += analogRead(PH_PIN);
    delay(10);
  }

  return total / SAMPLES;
}

void loop() {
  // Read and send pH sensor's raw ADC value
  Serial.println(readAveragedSensor());

  // Receive LED commands from Python
  while (Serial.available() > 0) {
    char command = Serial.read();

    if (command == 'R') {
      digitalWrite(LED_PIN, HIGH);
    }

    if (command == 'G') {
      digitalWrite(LED_PIN, LOW);
    }
  }

  delay(900);
}
