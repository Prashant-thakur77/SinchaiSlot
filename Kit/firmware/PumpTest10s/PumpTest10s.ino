// Pump only: pump on NC, relay LOW. Use ControllerA from original bench ZIP. Disconnect Supply 2 before flash.
#include <Arduino.h>
#include <Wire.h>


// PDF circuit only. Confirm both levels with load supply disconnected.
constexpr int RELAY_ON=HIGH, WET=LOW;
constexpr int GATE=25, RELAY=32, FLOAT_PIN=33, FLOW=27, POT=34;
constexpr int LIMIT_MA=500; // provisional bench cutoff, not a hardware fuse
// Standard INA219 at 0x40, R100 shunt, power-on continuous conversion.
bool readReg(uint8_t reg,uint16_t &val){
  Wire.beginTransmission(0x40);Wire.write(reg);
  if(Wire.endTransmission(false)!=0 || Wire.requestFrom((uint8_t)0x40,(size_t)2)!=2)return false;
  val=Wire.read()<<8;val|=Wire.read();return true;
}
volatile uint32_t ticks=0;
void IRAM_ATTR countPulse(){++ticks;}
bool pwmOK=false,inaOK=false,linked=false,armed=false,mill=false,running=false;
uint32_t pingAt=0,reportAt=0,sampleAt=0,selectedAt=0,armedAt=0,startAt=0,offAt=0,base=0;
int duty=0,ma=0,mv=0,knob=0;
bool picked=false;
uint32_t windowAt=0,windowBase=0;
int minMv=0,maxMv=0,peakMa=0;
const char *statusText="LOCKED";
char rx[16]; unsigned used=0;
void drive(int d){
  if(pwmOK && !ledcWrite(GATE,d)){
    ledcDetach(GATE);pinMode(GATE,OUTPUT);digitalWrite(GATE,LOW);
    pwmOK=false;running=false;armed=false;statusText="PWM_ERROR";d=0;
  }
  duty=d;
}
void haltLoad(const char *reason){
  bool report=running||armed;
  bool wasRunning=running; picked=false;
  int lastDuty=duty;
  if(running)offAt=millis();
  running=false;armed=false;statusText=reason;drive(0);
  if(wasRunning) Serial.printf("FLOW pulses=%lu duration_ms=%lu\n",(unsigned long)(ticks-base),(unsigned long)(millis()-startAt));
  if(report) Serial.printf("DIAG %s valid=%d mV=%d mA=%d min_mV=%d max_mV=%d peak_abs_mA=%d PWM_before=%d%%\n",
    reason,int(inaOK),mv,ma,minMv,maxMv,peakMa,lastDuty*100/255);
}
bool sensorReady(){return inaOK && mv>=4300 && mv<=5500 && abs(ma)<30;}
void requestLoad(bool wantMill){
  if(wantMill){haltLoad("MILL_DISABLED");return;}
  if(!linked || running)return;
  if(!armed){
    if(millis()-offAt<3000 || abs(ma)>=30){statusText="WAIT_STOP";return;}
    picked=true;mill=false;
    digitalWrite(RELAY,mill?RELAY_ON:!RELAY_ON);
    selectedAt=millis();statusText=mill?"MILL_LOCKED":"PUMP_LOCKED";return;
  }
  if(wantMill!=mill){haltLoad("RESELECT");return;}
  if(!sensorReady() || !pwmOK){haltLoad("CHECK_POWER");return;}
  if(!mill && digitalRead(FLOAT_PIN)!=WET){haltLoad("DRY");return;}
  armed=false;running=true;startAt=millis();base=ticks;windowBase=base;windowAt=startAt;
  statusText=mill?"MILL_RUN":"PUMP_RUN";
}
void setup(){
  pinMode(GATE,OUTPUT);digitalWrite(GATE,LOW);
  pinMode(RELAY,OUTPUT);digitalWrite(RELAY,!RELAY_ON);
  pinMode(FLOAT_PIN,INPUT_PULLUP);pinMode(FLOW,INPUT);
  attachInterrupt(digitalPinToInterrupt(FLOW),countPulse,RISING);
  Serial.begin(115200);Serial2.begin(19200,SERIAL_8E1,16,17);
  Wire.begin(21,22);Wire.setTimeOut(10);inaOK=true;
  pwmOK=ledcAttach(GATE,20000,8);drive(0);
  offAt=selectedAt=millis();
}
void loop(){
  if(linked && millis()-pingAt>650){linked=false;haltLoad("LINK_LOST");}
  if(armed && millis()-armedAt>=15000)haltLoad("EXPIRED");
  if((armed||running) && digitalRead(FLOAT_PIN)!=WET)haltLoad("DRY");
  if(millis()-sampleAt>=40){
    sampleAt=millis();knob=analogRead(POT)*100/4095;
    if(inaOK){
      uint16_t bus,shunt;
      inaOK=readReg(2,bus) && readReg(1,shunt) && !(bus&1);
      if(inaOK){mv=(bus>>3)*4;ma=int16_t(shunt)/10;}
    }
    if(!inaOK){mv=ma=0;if(running||armed)haltLoad("INA_ERROR");}
    else if(running || armed){
      if(mv<minMv)minMv=mv;
      if(mv>maxMv)maxMv=mv;
      if(abs(ma)>peakMa)peakMa=abs(ma);
      if(abs(ma)>=LIMIT_MA)haltLoad("CURRENT");
      else if(mv<4300)haltLoad("UNDERVOLTAGE");
      else if(mv>5500)haltLoad("OVERVOLTAGE");
    }
  }
  for(int n=0;n<48 && Serial2.available();++n){
    char c=Serial2.read();
    if(c=='\r')continue;
    if(c=='\n'){
      rx[used]=0;used=0;
      if(!strcmp(rx,"PING")){linked=true;pingAt=millis();}
      else if(!strcmp(rx,"STOP"))haltLoad("STOPPED");
      else if(!strcmp(rx,"PUMP"))requestLoad(false);
      else if(!strcmp(rx,"MILL"))requestLoad(true);
    }else if(used<sizeof(rx)-1)rx[used++]=c;
  }
  if(Serial.available()){
    char c=Serial.read();
    if(c=='*'||c=='0')haltLoad("STOPPED");
    else if(c=='a' && !running && !armed){
      if(!picked)statusText="SELECT_PUMP";
      else if(!linked || !pwmOK || !sensorReady() || millis()-selectedAt<500 ||
         millis()-offAt<3000)statusText="CHECK_LINK_POWER";
      else if(!mill && digitalRead(FLOAT_PIN)!=WET)statusText="DRY";
      else {minMv=maxMv=mv;peakMa=abs(ma);armed=true;armedAt=millis();statusText=mill?"MILL_ARMED":"PUMP_ARMED";}
    }
  }
  if(running){
    uint32_t t=millis()-startAt;
    if(millis()-windowAt>=1500UL){
      uint32_t nowTicks=ticks;
      if(nowTicks-windowBase<2)haltLoad("NO_FLOW");
      windowAt=millis();windowBase=nowTicks;
    }
    if(running && t>=10000UL)haltLoad("DONE");
    if(running){
      int cap=77+knob*76/100; // 30–60 percent
      int ramp=64+int(t/5);
      drive(ramp<cap?ramp:cap);
    }
  }
  if(millis()-reportAt>=200){
    reportAt=millis();char msg[100];
    snprintf(msg,sizeof(msg),"B %s %d %d %d %d %d %lu",!pwmOK?"PWM_ERROR":(!inaOK?"INA_ERROR":statusText),
      digitalRead(FLOAT_PIN),knob,mv,ma,duty*100/255,(unsigned long)ticks);
    Serial2.println(msg);Serial.println(msg);
  }
  delay(1);
}
