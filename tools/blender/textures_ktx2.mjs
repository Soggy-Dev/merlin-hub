// Turns .webp texture maps into the .ktx2 files the hall uses: four times less graphics memory, same picture.
// In a folder of its own: npm i ktx2-encoder sharp   then   node textures_ktx2.mjs <map.webp> <frontend/public/hall/tex>
import { encodeToKTX2 } from "ktx2-encoder"; import sharp from "sharp"; import fs from "fs"; import path from "path";
const [,, src, out] = process.argv, name = path.basename(src, ".webp"), kind = /_nor_gl$/.test(name) ? "normal" : /_Rough$/.test(name) ? "rough" : "colour";
const imageDecoder = async (b) => { const { data, info } = await sharp(b).flip().ensureAlpha().raw().toBuffer({ resolveWithObject: true }); return { data: new Uint8Array(data), width: info.width, height: info.height }; }; // upside down, as the hall expects
const t = Date.now(), k = await encodeToKTX2(new Uint8Array(fs.readFileSync(src)), { isUASTC: true, uastcLDRQualityLevel: 2, enableRDO: true, rdoQualityLevel: kind === "colour" ? 1 : 0.6, needSupercompression: true, generateMipmap: true, isKTX2File: true, isPerceptual: kind === "colour", isSetKTX2SRGBTransferFunc: kind === "colour", isNormalMap: kind === "normal", imageDecoder });
fs.writeFileSync(path.join(out, name + ".ktx2"), k); console.log(name, (k.length / 1e6).toFixed(2), "MB", ((Date.now() - t) / 1000).toFixed(1), "s");
