#include <Arduino.h>
#include <Wire.h>
#include <Keypad.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

Adafruit_SSD1306 oled(128,64,&Wire,-1);
char keys[4][3]={{'1','2','3'},{'4','5','6'},{'7','8','9'},{'*','0','#'}};
byte rows[]={13,14,18,19}, cols[]={23,25,26};
Keypad pad(makeKeymap(keys),rows,cols,4,3);
bool screen=false,online=false;
uint32_t lastRx=0,lastPing=0;
char line[96],state[20]="WAIT";
unsigned pos=0;
int water=0,knob=0,ma=0,mv=0,duty=0;
unsigned long pulses=0;
char choice='-';

void show(){
  if(!screen)return;
  oled.clearDisplay();oled.setCursor(0,0);
  oled.println("SINCHAISLOT  BENCH");
  if(!online) oled.println("B OFFLINE");
  else {
    oled.println(state);
    oled.printf("F%d Knob%d%% PWM%d%%\n",water,knob,duty);
    oled.printf("%dmV %dmA\n",mv,ma);
    oled.printf("Flow pulses %lu\n",pulses);
    oled.println("1 Pump   2 Mill");
    oled.printf("Pick %c  # Confirm\n",choice);
    oled.println("* Stop");
  }
  oled.display();
}
void setup(){
  Serial.begin(115200);Serial2.begin(19200,SERIAL_8E1,16,17);
  Wire.begin(21,22);
  screen=oled.begin(SSD1306_SWITCHCAPVCC,0x3C,true,false);
  if(screen){oled.setTextSize(1);oled.setTextColor(SSD1306_WHITE);}
  show();
}
void loop(){
  if(millis()-lastPing>=150){lastPing=millis();Serial2.println("PING");}
  while(Serial2.available()){
    char c=Serial2.read();
    if(c=='\n'){
      line[pos]=0;pos=0;
      if(sscanf(line,"B %19s %d %d %d %d %d %lu",state,&water,&knob,&mv,&ma,&duty,&pulses)==7){
        lastRx=millis();online=true;Serial.println(line);show();
      }
    }else if(pos<sizeof(line)-1)line[pos++]=c;
  }
  if(online && millis()-lastRx>800){online=false;choice='-';Serial2.println("STOP");show();}
  char key=pad.getKey();
  if(Serial.available()) key=Serial.read();
  if(key=='*'||key=='0'){Serial2.println("STOP");choice='-';show();}
  else if(online && (key=='1'||key=='2')){choice=key;show();}
  else if(online && key=='#' && choice!='-'){
    Serial2.println(choice=='1'?"PUMP":"MILL");choice='-';show();
  }
  delay(1);
}
