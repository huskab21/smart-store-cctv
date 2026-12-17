import { clerkMiddleware } from "@clerk/nextjs/server";

// Nothing is protected; Clerk only needs to see requests so auth() works in the join form's server action.
export default clerkMiddleware();

export const config = {
  matcher: [
    // Skip Next.js internals, static files and the plain-HTML /demo/ and /shelf/ apps.
    "/((?!_next|demo/|shelf/|sw\\.js|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest|mp4|webm|task|wasm|tflite)).*)",
  ],
};
