
import os
import json
import time
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)


def analyze_listing(text: str) -> dict:

    prompt = f"""
    Analyze this food donation information.

    Food information: {text}

    Return JSON with these exact fields:
    food_name, food_category, quantity, unit, description,
    prepared_at, storage_condition, location,
    pickup_deadline, missing_fields, uncertain_fields.

    Rules:
    - Extract all information accurately.
    - Map category to food_category.
    - Map preparation_time to prepared_at.
    - "prepared at 5 PM" means prepared_at is "5 PM".
    - "pickup by 8 PM" means pickup_deadline is "8 PM".
    - Never invent missing information.
    - Use null for unknown values.
    - Add missing required fields to missing_fields.
    - Add unclear information to uncertain_fields.
    - Do not certify food as safe or fresh.
    - Return valid JSON only.
    """

    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model="gemini-3.8-flash",
                contents=prompt,
                config={"response_mime_type": "application/json"}
            )

            return json.loads(response.text)

        except Exception as error:
            error_text = str(error)

            if attempt < 2 and ("503" in error_text or "429" in error_text):
                print(f"Temporary error. Retrying... {attempt + 2}/3")
                time.sleep(2)
            else:
                print("AI service unavailable or request failed.")
                print(error_text)
                raise


if __name__ == "__main__":

    food = "50 sandwiches, 50 pieces, prepared at 5 PM, stored in refrigerator, pickup from Lahore by 8 PM."

    try:
        result = analyze_listing(food)
        print("\nFood Analysis Result:")
        print(json.dumps(result, indent=4))

    except Exception:
        print("\nPlease enter food details manually or try again later.")
