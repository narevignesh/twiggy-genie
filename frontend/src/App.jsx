import { BrowserRouter } from "react-router-dom";
import { MotionConfig } from "framer-motion";
import { AppProvider } from "./context/AppContext";
import { AppRouter } from "./routes/AppRouter";

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <BrowserRouter>
        <AppProvider>
          <AppRouter />
        </AppProvider>
      </BrowserRouter>
    </MotionConfig>
  );
}
