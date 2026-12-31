import { gunzipSync, strFromU8 } from "fflate";

declare global {
  interface Window {
    paperReader?: Pick<
      typeof import("pdfjs-dist"),
      "getDocument" | "PDFWorker"
    >;
  }
}

function unpack(id: string) {
  return gunzipSync(
    Uint8Array.from(atob(document.getElementById(id)!.textContent!), (c) =>
      c.charCodeAt(0),
    ),
  );
}

export async function readPDF(
  file: File,
  progress: (message: string) => void,
  signal: AbortSignal,
) {
  if (file.size > 50 * 1024 * 1024) throw Error("Choose a PDF up to 50 MB.");
  progress("Opening PDF…");
  const data = await file.arrayBuffer();
  signal.throwIfAborted();
  if (!window.paperReader) {
    const script = document.createElement("script");
    script.textContent = strFromU8(unpack("reader"));
    document.head.append(script);
    script.remove();
  }
  const { getDocument, PDFWorker } = window.paperReader!;
  const url = URL.createObjectURL(
    new Blob([strFromU8(unpack("worker"))], { type: "text/javascript" }),
  );
  const port = new Worker(url);
  const worker = PDFWorker.create({ port });
  // Text extraction only. Never start the viewer, scripting sandbox or XFA forms.
  const options = {
    data,
    worker,
    isEvalSupported: false,
    enableXfa: false,
    disableFontFace: true,
    useWorkerFetch: false,
    useWasm: false,
    disableWorkerRendering: true,
    disableAutoFetch: true,
    disableStream: true,
  };
  const task = getDocument(options);
  const stop = () => {
    void task.destroy();
  };
  signal.addEventListener("abort", stop);
  try {
    const doc = await Promise.race([
      task.promise,
      new Promise<never>((_, reject) =>
        port.addEventListener(
          "error",
          () => reject(Error("PDF reader unavailable")),
          { once: true },
        ),
      ),
    ]);
    if (doc.numPages > 300) throw Error("Choose a PDF with at most 300 pages.");
    const pages: string[] = [];
    for (let n = 1; n <= doc.numPages; n++) {
      signal.throwIfAborted();
      progress("Reading page " + n + " of " + doc.numPages);
      const page = await doc.getPage(n);
      const { items } = await page.getTextContent();
      let text = "";
      for (const item of items) {
        if ("str" in item) text += item.str + (item.hasEOL ? "\n" : "");
      }
      pages.push(text);
      page.cleanup();
    }
    if (!pages.some((p) => /\p{L}{2}/u.test(p)))
      throw Error("No readable text was found. This PDF may be scanned.");
    return pages;
  } catch (error) {
    if (error instanceof Error && error.name === "PasswordException")
      throw Error("This PDF is encrypted or password protected.");
    if (
      error instanceof Error &&
      /^(Choose a PDF|No readable text)/.test(error.message)
    )
      throw error;
    throw Error("This PDF could not be read. It may be damaged.");
  } finally {
    signal.removeEventListener("abort", stop);
    await task.destroy();
    worker.destroy();
    port.terminate();
    URL.revokeObjectURL(url);
  }
}
