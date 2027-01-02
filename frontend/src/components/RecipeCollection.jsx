import { useState } from 'react';
import { useParams } from 'react-router-dom';
import RecipeDetail from './RecipeDetail';
import RecipeGrid from './RecipeGrid';

/**
 * Recipe cards, or the one recipe in the address. `items` is [{ id, recipe }],
 * `head` goes above the cards, `foot` below them, and `renderAction` draws one recipe's
 * button from { id, recipe, swaps, waiting }, where the recipe has the swaps in use.
 * With `onSwapsFound`, an opened recipe looks for swaps, knowing the cook has `ingredients`.
 * `shopping` is the shopping list from useShopping.
 */
export default function RecipeCollection({
  items, basePath, backLabel, head, foot, renderAction, showMissing = false, profile, checks, setChecks, deal,
  ingredients, onSwapsFound, shopping,
}) {
  const { recipeId } = useParams();
  const [chats, setChats] = useState({});
  const open = items.find((item) => String(item.id) === recipeId);

  if (!open) {
    return (
      <div className="page wrap">
        {head}
        <RecipeGrid items={items} basePath={basePath} checks={checks} showMissing={showMissing} deal={deal} />
        {foot}
      </div>
    );
  }
  const { id, recipe } = open;
  return (
    <RecipeDetail
      key={id}
      id={id}
      recipe={recipe}
      basePath={basePath}
      backLabel={backLabel}
      showMissing={showMissing}
      profile={profile}
      ingredients={ingredients}
      shopping={shopping}
      onSwapsFound={onSwapsFound && ((swaps) => onSwapsFound(id, swaps))}
      renderAction={(cooking) => renderAction({ id, ...cooking })}
      checks={checks[id]}
      setCheck={(text, value) => setChecks((all) => ({ ...all, [id]: { ...all[id], [text]: value } }))}
      chat={chats[id] || []}
      setChat={(update) => setChats((all) => ({ ...all, [id]: update(all[id] || []) }))}
    />
  );
}
