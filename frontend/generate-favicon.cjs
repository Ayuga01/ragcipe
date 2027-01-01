const { Resvg } = require('@resvg/resvg-js');
const fs = require('fs');
const path = require('path');


const svg = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <circle cx="32" cy="32" r="31" fill="#1d3a92"/>
  <circle cx="32" cy="32" r="26" fill="#fff"/>
  <g transform="translate(12 11) scale(.62)">
    <path d="M32 15c13-6 27 3 27 18S47 59 32 59 5 48 5 33s14-24 27-18Z" fill="#e8432e"/>
    <path d="M32 17c-4-6-10-7-15-5 4 1 7 4 7 8 3-1 6 0 8 6 2-6 5-7 8-6 0-4 3-7 7-8-5-2-11-1-15 5Z" fill="#3f9148"/>
  </g>
</svg>
`;

async function generate() {
  const publicDir = path.join(__dirname, 'public');
  
  // Clean old favicon if any
  try {
    const oldViteSvg = path.join(publicDir, 'vite.svg');
    if (fs.existsSync(oldViteSvg)) fs.unlinkSync(oldViteSvg);
  } catch (err) {}

  const renderPng = (size) => {
    const resvg = new Resvg(svg, {
      fitTo: { mode: 'width', value: size },
    });
    return resvg.render().asPng();
  };

  fs.writeFileSync(path.join(publicDir, 'favicon-16x16.png'), renderPng(16));
  fs.writeFileSync(path.join(publicDir, 'favicon-32x32.png'), renderPng(32));
  fs.writeFileSync(path.join(publicDir, 'apple-touch-icon.png'), renderPng(180));

  fs.writeFileSync(path.join(publicDir, 'favicon.ico'), renderPng(32));

  console.log('Favicon generation complete.');
}

generate().catch(console.error);
