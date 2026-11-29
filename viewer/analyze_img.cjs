const fs = require('fs');
const { PNG } = require('pngjs');

fs.createReadStream('C:/Users/abhij/.gemini/antigravity/brain/3ac3c0b0-ecd2-4c50-bf33-4e685e64c44f/test_gate1_ply_render.png')
  .pipe(new PNG())
  .on('parsed', function() {
    let nonBg = 0;
    const total = this.width * this.height;
    for (let y = 0; y < this.height; y++) {
      for (let x = 0; x < this.width; x++) {
        const idx = (this.width * y + x) * 4;
        const r = this.data[idx], g = this.data[idx+1], b = this.data[idx+2];
        if (Math.abs(r - 28) > 15 || Math.abs(g - 32) > 15 || Math.abs(b - 38) > 15) {
          nonBg++;
        }
      }
    }
    console.log('Total pixels:', total, 'Non-bg pixels:', nonBg, 'Percentage:', (nonBg/total*100).toFixed(2) + '%');
  });
