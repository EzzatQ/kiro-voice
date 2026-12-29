// The voice model, away from the page's drawing. Started from a `blob:` address, see voice-model.mjs.
import * as ort from './voice/ort.mjs'
import { BANDS, features, unit } from './voiceprint.mjs?v=0.1.0+dev.20261229.27'

let session = null
const work = {
  async open({ model, runtime }) {
    ort.env.wasm.numThreads = 1
    ort.env.wasm.wasmBinary = runtime
    session = await ort.InferenceSession.create(model, { executionProviders: ['wasm'] })
    await work.print({ samples: new Float32Array(16000) })     // the first one is slow
  },
  async print({ samples }) {
    const { data, frames } = features(samples)
    const got = await session.run({ [session.inputNames[0]]: new ort.Tensor('float32', data, [1, frames, BANDS]) })
    return unit(got[session.outputNames[0]].data)
  },
}
let turn = Promise.resolve()   // one after the other, so answers come in the order of the questions
onmessage = ({ data }) => {
  turn = turn.then(() => work[data.t](data)).then((result) => postMessage({ id: data.id, result }), (e) => postMessage({ id: data.id, error: String((e && e.message) || e) }))
}
