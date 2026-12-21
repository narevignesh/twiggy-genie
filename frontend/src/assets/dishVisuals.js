import heroFeastImg from "./images/hero-feast.jpg";
import dishPizzaImg from "./images/dish-pizza.jpg";
import dishBiryaniImg from "./images/dish-biryani.jpg";
import dishIndianImg from "./images/dish-indian.jpg";
import dishAsianImg from "./images/dish-asian.jpg";

export const HERO_BANNER_IMAGE = heroFeastImg;

export const CUISINE_CATEGORIES = [
  { id: "South Indian", label: "South Indian", image: dishIndianImg },
  { id: "North Indian", label: "North Indian", image: dishIndianImg },
  { id: "Biryani", label: "Biryani", image: dishBiryaniImg },
  { id: "Pizza", label: "Pizza", image: dishPizzaImg },
  { id: "Chinese", label: "Asian & Chinese", image: dishAsianImg },
  { id: "Fast Food", label: "Fast Food", image: heroFeastImg },
];

export const AI_PROMPT_SUGGESTIONS = [
  "Find vegetarian restaurants in Bengaluru",
  "Show me a restaurant menu and recommend a veg dish",
  "View my cart",
  "Preview my order",
];

/**
 * Resolve decorative photography for backend restaurant/dish cards based on
 * cuisine/name keywords. Never alters prices, ratings, or availability.
 */
export function getFoodVisual({ cuisine = "", name = "" } = {}) {
  const text = `${cuisine} ${name}`.toLowerCase();
  if (text.includes("pizza") || text.includes("italian") || text.includes("pasta")) {
    return dishPizzaImg;
  }
  if (text.includes("biryani") || text.includes("pulao") || text.includes("rice")) {
    return dishBiryaniImg;
  }
  if (
    text.includes("asian") ||
    text.includes("sushi") ||
    text.includes("chinese") ||
    text.includes("noodle") ||
    text.includes("momos") ||
    text.includes("manchurian")
  ) {
    return dishAsianImg;
  }
  if (text.includes("burger") || text.includes("fast food") || text.includes("sandwich")) {
    return heroFeastImg;
  }
  return dishIndianImg;
}
