const fs = require('node:fs');
const places = [
  ['Joshimath',30.556,79.564,87],['Tapovan',30.503,79.637,78],
  ['RainI',30.487,79.632,91],['Pandukeshwar',30.627,79.585,73],
  ['Ghat',30.438,79.475,65],['Nandprayag',30.332,79.327,68],
  ['Chamoli',30.402,79.32,53],['Gopeshwar',30.402,79.326,42],
  ['Karnaprayag',30.258,79.217,61],['Pipalkoti',30.431,79.407,56],
  ['Tharali',30.15,79.57,49],['Deval',30.14,79.72,38],
  ['Gauchar',30.29,79.12,32],['Pokhari',30.30,79.32,27],
  ['Dewal',30.20,79.64,44],['Dasholi',30.37,79.43,36],
  ['Mandol',30.46,79.28,24],['Birahi',30.46,79.46,71],
  ['Sutol',30.40,79.57,82],['Lata',30.51,79.53,58],
  ['Auli',30.53,79.57,39],['Urgaon',30.36,79.22,19],
  ['Nijmula',30.45,79.37,46],['Lohajung',30.18,79.76,22]
];
const level = n => n >= 80 ? 'Red' : n >= 60 ? 'Orange' : n >= 40 ? 'Yellow' : 'Green';
const reasons = {
  Red: ['Heavy forecast rainfall','Steep nearby slopes','Wet soil conditions'],
  Orange: ['Elevated forecast rainfall','Nearby drainage channels','Moderate soil saturation'],
  Yellow: ['Recent rainfall','Moderate slope susceptibility'],
  Green: ['Low forecast rainfall','Lower slope susceptibility']
};
const data = places.map(([name,lat,lon,score],i) => ({id:`CH-${String(i+1).padStart(3,'0')}`,name: name === 'RainI' ? 'Raini' : name, lat,lon,score,risk_level:level(score),top_reasons:reasons[level(score)],forecast_time:'2026-12-28T06:00:00Z',rainfall_mm:Math.round(score*1.35),soil_moisture:Math.round(20+score*0.65),source:'simulated'}));
fs.mkdirSync('frontend/src/data',{recursive:true});
fs.writeFileSync('frontend/src/data/villages.json',JSON.stringify(data,null,2)+'\n');
