/*!
 * \file   Creature.h
 * \brief  Creature class
 *
 *  Copyright (C) 2011-2017  OpenDungeons Team
 *
 *  This program is free software: you can redistribute it and/or modify
 *  it under the terms of the GNU General Public License as published by
 *  the Free Software Foundation, either version 3 of the License, or
 *  (at your option) any later version.
 *
 *  This program is distributed in the hope that it will be useful,
 *  but WITHOUT ANY WARRANTY; without even the implied warranty of
 *  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *  GNU General Public License for more details.
 *
 *  You should have received a copy of the GNU General Public License
 *  along with this program.  If not, see <http://www.gnu.org/licenses/>.
 */

#ifndef CREATURE_H
#define CREATURE_H

#include "entities/MovableGameEntity.h"
#include "entities/CreatureActivity.h"
#include "eventsystem/CreatureMoved.h"
#include "eventsystem/Subject.h"


#include <Ogre.h>
#include <Ogre.h>
#include <CEGUI/EventArgs.h>

#include <memory>
#include <string>

class Building;
class Creature;
class CreatureAction;
class CreatureEffectDigTile;
class CreatureEffect;
class CreatureDefinition;
class CreatureOverlayStatus;
class CreatureSkill;
class DraggableTileContainer;
class GameMap;
class ODPacket;
class Room;
class Weapon;

enum class CreatureActionType;
enum class CreatureMoodLevel;
enum class SkillType;

namespace CEGUI
{
class Window;
}

namespace Ogre
{
class ParticleSystem;
}

enum class CreatureSound
{
    Pickup,
    Drop,
    Attack,
    Die,
    Slap,
    Dig
};

class CreatureSkillData
{
public:
    CreatureSkillData(const CreatureSkill* skill, uint32_t cooldown, uint32_t warmup) :
        mSkill(skill),
        mCooldown(cooldown),
        mWarmup(warmup)
    {
    }

    const CreatureSkill* mSkill;
    uint32_t mCooldown;
    uint32_t mWarmup;
};

//! Class used on server side to link creature effects (spells, slap, ...) with particle effects
class CreatureParticleEffect : public EntityParticleEffect
{
public:
    CreatureParticleEffect(Creature& creature, const std::string& name, const std::string& script, int32_t nbTurnsEffect,
        CreatureEffect* effect);

    virtual ~CreatureParticleEffect();

    virtual EntityParticleEffectType getEntityParticleEffectType() const override
    { return EntityParticleEffectType::creature; }

    CreatureEffect* mEffect;
    Creature& mCreature;
};

/*! \class Creature Creature.h
 *  \brief Position, status, and AI state for a single game creature.
 *
 *  The creature class is the place where an individual creature's state is
 *  stored and manipulated.  The creature class is also used to store creature
 *  class descriptions, since a class decription is really just a subset of the
 *  overall creature information.  This is not really an optimal design and
 *  will probably be refined later but it works fine for now and the code
 *  affected by this change is relatively limited.
 */
class Creature: public MovableGameEntity, public Subject
{
    friend class ODClient;
public:
    
    bool parkingBit;
    
    bool parkedBit;
    
    CreatureEffectDigTile* mDiggingEffect;
    
    static const int32_t NB_TURNS_BEFORE_CHECKING_TASK;

    //! \brief Constructor for creatures. It generates an unique name
    Creature(GameMap* gameMap, const CreatureDefinition* definition, Seat* seat, Ogre::Vector3 position = Ogre::Vector3(0.0f,0.0f,0.0f));
    virtual ~Creature();

    static const uint32_t NB_OVERLAY_HEALTH_VALUES;

    virtual GameEntityType getObjectType() const override;

    virtual void addToGameMap(GameMap* gameMap = nullptr) override;
    virtual void removeFromGameMap(GameMap* gameMap = nullptr) override;

    bool canDisplayStatsWindow(Seat* seat) override
    { return true; }
    void createStatsWindow() override;
    void destroyStatsWindow();
    bool CloseStatsWindow(const CEGUI::EventArgs& /*e*/);
    void updateStatsWindow(const std::string& txt);
    std::string getStatsText();

    //! \brief Get the level of the object
    inline unsigned int getLevel() const
    { return mLevel; }

    inline double getHP(Tile *tile) const override
    { return mHp; }

    bool isAlive() const;

    //! \brief Gets the maximum HP the creature can have currently
    inline double getMaxHp() const
    { return mMaxHP; }

    //! \brief Gets the maximum HP the creature can have currently
    inline double getHP() const
    { return mHp; }

    //! \brief Gets the current dig rate
    inline double getDigRate() const
    { return mDigRate; }

    //! \brief Gets the current claim rate
    inline double getClaimRate() const
    { return mClaimRate; }

    //! \brief Gets pointer to the Weapon in left hand
    inline const Weapon* getWeaponL() const
    { return mWeaponL; }

    //! \brief Gets pointer to the Weapon in right hand
    inline const Weapon* getWeaponR() const
    { return mWeaponR; }

    //! \brief Pointer to the creatures home tile, where its bed is located
    inline Tile* getHomeTile() const
    { return mHomeTile; }

    //! \brief Pointer to the creature type specification
    inline const CreatureDefinition* getDefinition() const
    { return mDefinition; }

    inline CreatureMoodLevel getMoodValue() const
    { return mMoodValue; }

    //! \brief What the creature is doing, for the creature panel. On the server it is derived from the
    //! creature actions, on a client it is the last value received from the server.
    CreatureActivity getActivity() const;

    //! \brief Experience gathered towards the next level, between 0 and 1 (1 at the maximum level)
    double getExperienceProgress() const;
    //! \brief Turns left until the creature can attack again
    uint32_t getAttackRecoveryTurns() const { return mAttackRecoveryTurns; }
    //! \brief Turns the recovery after the last attack lasts in total
    uint32_t getAttackRecoveryDuration() const { return mAttackRecoveryDuration; }
    //! \brief Counter increased at every attack, so that a client can tell two attacks with the same
    //! remaining turns apart
    uint32_t getAttackRecoverySerial() const { return mAttackRecoverySerial; }
    //! \brief Whether experience and attack recovery were received from the server. Only a client sets it,
    //! and only if the server sent them.
    bool hasProgressInformation() const { return mHasProgressInformation; }

    inline int32_t getNbTurnFurious() const
    { return mNbTurnFurious; }

    void setPosition(const Ogre::Vector3& v, GameMap *gameMap = nullptr ) override;

    //! \brief Gets the move speed on the current tile.
    virtual double getMoveSpeed() const override;

    //! \brief Gets the move speed on the current tile.
    double getMoveSpeed(Tile* tile) const;

    //! \brief Gets the creature depending the terrain type.
    inline double getMoveSpeedGround() const
    { return mGroundSpeed; }
    inline double getMoveSpeedWater() const
    { return mWaterSpeed; }
    inline double getMoveSpeedLava() const
    { return mLavaSpeed; }

    inline int32_t getKoTurnCounter() const
    { return mKoTurnCounter; }

    //! \brief Updates the entity path, movement, and direction, and creature attack time
    //! \param timeSinceLastFrame the elapsed time since last displayed frame in seconds.
    virtual void update(Ogre::Real timeSinceLastFrame) override;

    bool parkToWallTile(Tile* wallTile, Tile* nTile);
    
    bool setDestination(Tile* tile);

    //! \brief Server side. Checks that the creature can still walk the path it is following and,
    //! if it cannot, looks for another way to the same destination. Tiles the creature could walk
    //! on when the path was computed can stop being walkable while it is on its way, which is what
    //! happens to a bridge over lava or water that is sold or destroyed.
    void checkWalkPathIsStillValid();

    //! \brief Server side. Checks that the creature is standing somewhere it can stand and, if it
    //! is not, puts it back on the closest tile where it can. A creature on a tile it cannot walk
    //! on has a null move speed, so it can never leave by itself.
    void checkStandsOnWalkableTile();

    //! \brief Picks a destination far away in the visible tiles and goes there
    //! Returns true if a valid Tile was found. The creature will go there
    //! Returns false if no reachable Tile was found
    bool wanderRandomly(const std::string& animationState);

    void setHP(double nHP);

    void heal(double hp);

    inline void setHomeTile(Tile* ht)
    { mHomeTile = ht; }

    //! \brief Set the level of the creature
    void setLevel(unsigned int level);

    //! \brief Called when the creature dies or is KO to death. triggers death animation, stops
    //! the creature job and drops what it is carrying
    void dropCarriedEquipment();

    /*! \brief The main AI routine which decides what the creature will do and carries out that action.
     *
     * The doUpkeep routine is the heart of the Creature AI subsystem.  The other,
     * higher level, functions such as GameMap::doUpkeep() ultimately just call this
     * function to make the creatures act.
     *
     * The function begins in a pre-cognition phase which prepares the creature's
     * brain state for decision making.  This involves generating lists of known
     * about creatures, either through sight, hearing, keeper knowledge, etc, as
     * well as some other bookkeeping stuff.
     *
     * Next the function enters the cognition phase where the creature's current
     * state is examined and a decision is made about what to do.  The state of the
     * creature is in the form of a queue, which is really used more like a stack.
     * If the queue is empty,  the 'idle' action is used. It acts as a "last resort"
     * for when the creature completely runs out of things to do. Other actions such
     * as 'walkToTile' or 'job' can be pushed to  determine the what the creature
     * will do. Once the action is finished (because the creature is tired or there is
     * nothing related to do), the action will be popped and the previous one will be
     * used (if any - idle otherwise). This allows actions to be carried out recursively,
     * i.e. if a creature is trying to dig a tile and it is not nearby it can begin
     * walking toward the tile as a new action, and when it arrives at the tile it will
     * revert to the 'digTile' action.
     */
    void doUpkeep() override;

    //! \brief Computes the visible tiles and tags them to know which are visible
    void computeVisibleTiles();

    virtual bool isAttackable(Tile* tile, Seat* seat) const override;

    double getPhysicalDefense() const;
    double getMagicalDefense() const;
    double getElementDefense() const;

    //! \brief Check whether a creature has earned one level. If yes, handle leveling it up
    void checkLevelUp();

    //! \brief Updates the lists of tiles within sight radius.
    //! And the tiles the creature can "see" (removing the ones behind walls).
    void updateTilesInSight();

    //! \brief Loops over the visibleTiles and adds all enemy creatures in each tile to a list which it returns.
    std::vector<GameEntity*> getVisibleEnemyObjects();

    //! \brief Loops over objectsToCheck and returns a vector containing all the ones which can be reached via a valid path.
    std::vector<GameEntity*> getReachableAttackableObjects(const std::vector<GameEntity*> &objectsToCheck);

    //! \brief Loops over objectsToCheck and returns a vector containing all the creatures in the list.
    std::vector<GameEntity*> getCreaturesFromList(const std::vector<GameEntity*> &objectsToCheck, bool workersOnly);

    //! \brief Loops over the visibleTiles and adds all allied creatures in each tile to a list which it returns.
    std::vector<GameEntity*> getVisibleAlliedObjects();

    //! \brief Loops over the visibleTiles and returns any creatures in those tiles
    //! allied with the given seat (or if invert is true, does not allied)
    std::vector<GameEntity*> getVisibleForce(Seat* seat, bool invert);

    //! \brief Conform: GameEntity functions handling covered tiles
    std::vector<Tile*> getCoveredTiles() override;
    Tile* getCoveredTile(int index) override;
    uint32_t numCoveredTiles() const override;

    //! \brief Conform: AttackableObject - Deducts a given amount of HP from this creature.
    double takeDamage(GameEntity* attacker, double absoluteDamage, double physicalDamage, double magicalDamage, double elementDamage,
        Tile *tileTakingDamage, bool ko) override;

    //! \brief Conform: AttackableObject - Adds experience to this creature.
    void receiveExp(double experience);

    //! \brief performs the given attack on the given target
    void useAttack(CreatureSkillData& skillData, GameEntity& entityAttack,
        Tile& tileAttack, bool ko, bool notifyPlayerIfHit);

    //! \brief Returns true if the given action is queued in the action list. False otherwise
    bool isActionInList(CreatureActionType action) const;

    //! \brief Clears the action queue, except for the Idle action at the end.
    void clearActionQueue();

    //! \brief Computes the tiles visible for the creature and sends a message to the clients to mark those tiles. This function
    //! should be called on server side only
    void computeVisualDebugEntities();

    //! \brief Displays a mesh on all of the tiles in the list. This function should be called on client side only
    void refreshVisualDebugEntities(const std::vector<Tile*>& tiles);

    //! \brief Sends a message to the clients to stop displaying the tiles this creature sees
    void stopComputeVisualDebugEntities();

    //! \brief Destroy the meshes created by createVisualDebuggingEntities(). This function should be called on client side only
    void destroyVisualDebugEntities();

    //! \brief An accessor to return whether or not the creature has OGRE entities for its visual debugging entities.
    inline bool getHasVisualDebuggingEntities() const
    { return mHasVisualDebuggingEntities; }

    inline CreatureOverlayStatus* getOverlayStatus() const
    { return mOverlayStatus; }

    inline void setOverlayStatus(CreatureOverlayStatus* overlayStatus)
    { mOverlayStatus = overlayStatus; }

    //! \brief Get the text format of creatures in level files (already spawned at startup).
    //! \returns A string describing the IO format the creatures need to have in file.
    static std::string getCreatureStreamFormat();

    //! \brief Get a creature from a stream
    static Creature* getCreatureFromStream(GameMap* gameMap, std::istream& is);
    //! \brief Get a creature from a packet
    static Creature* getCreatureFromPacket(GameMap* gameMap, ODPacket& is);
    //! \brief Checks if the creature can be picked up. If yes, this function does the needed
    //! to prepare for the pickup (removing creature from GameMap, changing states, ...).
    //! Returns true if the creature can be picked up
    bool tryPickup(Seat* seat) override;
    void pickup() override;
    bool tryDrop(Seat* seat, Tile* tile) override;
    void drop(const Ogre::Vector3& v) override;
    bool resizeMeshAfterDrop() override;

    //! \brief sets the speed modifier (coef)
    void setMoveSpeedModifier(double modifier);
    void clearMoveSpeedModifier();

    //! \brief sets the defense modifier
    void setDefenseModifier(double phy, double mag, double ele);
    void clearDefenseModifier();

    //! \brief sets the strength modifier (coef)
    void setStrengthModifier(double modifier);
    void clearStrengthModifier();

    virtual double getAnimationSpeedFactor() const override
    { return mSpeedModifier; }

    inline void jobDone(double val)
    {
        mWakefulness -= val;
        if(mWakefulness < 0.0)
            mWakefulness = 0.0;
    }
    inline bool decreaseJobCooldown()
    {
        if(mJobCooldown <= 0)
            return true;

        --mJobCooldown;
        return false;
    }
    void setJobCooldown(int val);

    inline void foodEaten(double val)
    {
        mHunger -= val;
        if(mHunger < 0.0)
            mHunger = 0.0;
    }

    //! \brief Tells whether the creature can go through the given tile.
    bool canGoThroughTile(Tile* tile) const;

    virtual EntityCarryType getEntityCarryType(Creature* carrier) override;
    virtual void notifyEntityCarryOn(Creature* carrier) override;
    virtual void notifyEntityCarryOff(const Ogre::Vector3& position) override;

    bool canSlap(Seat* seat) override;
    void slap() override;

    void fireCreatureSound(CreatureSound sound);

    void itsPayDay();

    inline const std::vector<Tile*>& getVisibleTiles() const
    { return mVisibleTiles; }

    inline const std::vector<Tile*>& getTilesWithinSightRadius() const
    { return mTilesWithinSightRadius; }

    inline const std::vector<GameEntity*>& getVisibleEnemyObjects() const
    { return mVisibleEnemyObjects; }

    inline const std::vector<GameEntity*>& getVisibleAlliedObjects() const
    { return mVisibleAlliedObjects; }

    inline const std::vector<GameEntity*>& getReachableAlliedObjects() const
    { return mReachableAlliedObjects; }

    inline const std::vector<std::unique_ptr<CreatureAction>>& getActions() const
    { return mActions; }

    inline double getWakefulness() const
    { return mWakefulness; }

    inline void increaseWakefulness(double value)
    {
        mWakefulness += value;
        if(mWakefulness > 100.0)
            mWakefulness = 100.0;
    }

    void decreaseWakefulness(double value);

    inline double getHunger() const
    { return mHunger; }

    inline int32_t getGoldFee() const
    { return mGoldFee; }

    void decreaseGoldFee(int32_t value)
    {
        mGoldFee -= value;
        if(mGoldFee < 0)
            mGoldFee = 0;
    }

    inline int32_t getGoldCarried() const
    { return mGoldCarried; }

    inline void resetGoldCarried()
    { mGoldCarried = 0; }

    inline void addGoldCarried(int32_t gold)
    { mGoldCarried += gold; }

    inline uint32_t getOverlayHealthValue() const
    { return mOverlayHealthValue; }

    inline uint32_t getOverlayMoodValue() const
    { return mOverlayMoodValue; }

    inline int32_t getNbTurnsWithoutBattle() const
    { return mNbTurnsWithoutBattle; }

    inline void setNbTurnsWithoutBattle(int32_t nbTurnsWithoutBattle)
    { mNbTurnsWithoutBattle = nbTurnsWithoutBattle; }

    inline GameEntity* getCarriedEntity() const
    { return mCarriedEntity; }

    void carryEntity(GameEntity* carriedEntity);

    void releaseCarriedEntity();

    bool hasActionBeenTried(CreatureActionType actionType) const;

    void pushAction(std::unique_ptr<CreatureAction>&& action);
    void popAction();

    void fireCreatureRefreshIfNeeded();

    void fireChatMsgTookFee(int goldTaken);
    void fireChatMsgLeftDungeon();
    void fireChatMsgLeavingDungeon();
    void fireChatMsgBecameRogue();
    void fireChatMsgUnhappy();
    void fireChatMsgFurious();

    //! \brief Load creature definition according to @mDefinitionString
    //! This should be called before createMesh. This was formerly in CreateMesh
    //! but is now split out since this is needed on the server, while the mesh isn't.
    //! This is normally called by the constructor, but creatures loaded from the map files
    //! use a different constructor, and this is then called by the gameMap when other details have been loaded.
    void setupDefinition(GameMap& dtc, const CreatureDefinition& defaultWorkerCreatureDefinition);

    //! Called on server side to add an effect (spell, slap, ...) to this creature
    void addCreatureEffect(CreatureEffect* effect);

    //! Called on server side to add a finite presentation-only particle effect.
    void addParticleEffect(const std::string& effectScript, uint32_t nbTurns);

    bool removeCreatureEffect(CreatureEffect* effectForDeletion);

    //!\brief Returns true if the creature has an active slap effect
    bool hasSlapEffect() const
    { return mActiveSlapsCount > 0; }

    void addActiveSlapCount()
    { ++mActiveSlapsCount; }

    void removeActiveSlapCount()
    { --mActiveSlapsCount; }

    virtual void correctEntityMovePosition(Ogre::Vector2& position) override;

    //! \brief Called on client side and server side. true if the creature is hurt and false
    //! if at max HP or above
    bool isHurt() const;

    //! \brief Called on client side and server side. true if the creature is ko and false if not
    bool isKo() const;
    bool isKoDeath() const;
    bool isKoTemp() const;

    //! \brief Called on client side and server side. true if the creature is in prison and false if not
    bool isInPrison() const;

    //! Checks if the creature current walk path is still valid. This will be called if tiles passability changes (for
    //! example if a door is closed)
    void checkWalkPathValid();

    bool isTired() const;

    bool isHungry() const;

    void resetKoTurns();

    //! \brief Called when the creature is set in jail by dropping or brought by
    //! a worker. if prison is nullptr, the creature is freed
    void setInJail(Room* prison);

    inline Seat* getSeatPrison() const
    { return mSeatPrison; }

    inline bool isInContainment() const
    { return (mSeatPrison != nullptr); }

    inline int32_t getNbTurnsTorture() const
    { return mNbTurnsTorture; }

    inline void increaseTurnsTorture()
    { ++mNbTurnsTorture; }

    inline int32_t getNbTurnsPrison() const
    { return mNbTurnsPrison; }

    inline void increaseTurnsPrison()
    { ++mNbTurnsPrison; }

    virtual bool isDangerous(const Creature* creature, int distance) const override;

    virtual void clientUpkeep() override;

    virtual void exportToPacketForUpdate(ODPacket& os, Seat* seat) override;
    virtual void updateFromPacket(ODPacket& is) override;

    //! \brief Called when an angry creature wants to attack a natural enemy
    void engageAlliedNaturalEnemy(Creature& attacker);

    inline double getModifierStrength() const
    { return mModifierStrength; }

    void fight();

    void fightCreature(Creature& creature, bool ko, bool notifyPlayerIfHit);

    void flee();

    void sleep();

    void leaveDungeon();

    bool isWarmup() const;

    void computeCreatureOverlayHealthValue();

    //! \brief Search within listObjects the closest attackable one.
    //! If a target is found and can be attacked, returns true and
    //! attackedEntity, attackedTile will be set to the target closest tile and positionTile will
    //! be set to the best spot.
    //! If the creature should flee (ranged units attacked by melee), true is returned, positionTile is
    //! set to the tile where it should flee and attackedEntity = nullptr and attackedTile = nullptr
    //! If tilesFilter is empty, the creature will consider moving on visible tiles. If not, it will consider
    //! moving on the given tiles only
    //! If no suitable target is found, returns false
    bool searchBestTargetInList(const std::vector<GameEntity*>& listObjects, const std::vector<Tile*>& tilesFilter, GameEntity*& attackedEntity,
        Tile*& attackedTile, Tile*& positionTile, CreatureSkillData*& creatureSkillData);

    //! \brief Called when the creature changes seat (for example when it becomes rogue or after torture)
    void changeSeat(Seat* newSeat);

    void stopWalking();
    
    void showOutliner();

    void removeOutliner();

    void maxAmbient();

    void normalizeAmbient();

    //! \brief Whether a keeper could take this creature over with the possession spell now: it
    //! has to be alive, on the map, neither knocked out nor in prison, and not possessed already.
    bool canBePossessed() const;

    //! \brief Called on server side when the given player takes this creature over. Until
    //! stopPossession() is called, the creature does nothing on its own: it only walks and acts
    //! when the player asks it to.
    void startPossession(Player& player);

    //! \brief Called on server side to give the creature back to its own will. The reason is
    //! shown to the player who possessed it.
    void stopPossession(const std::string& reason);

    //! \brief The player possessing this creature, nullptr if none. Server side only.
    inline Player* getPossessor() const
    { return mPossessor; }

    //! \brief Called on server side when the possessing player walks the creature to dest. The
    //! client moves the creature itself and sends where it got to every few frames. The server
    //! follows the same way, from point to point, if the creature can walk in a straight line
    //! from the last point it was given to dest, and returns false otherwise.
    bool possessedMoveTo(const Ogre::Vector2& dest);

    //! \brief Where the server will have the possessed creature once it has walked all the
    //! way the client sent it: the last point it was given, or where it is if it got there.
    //! The client is put back there when it sends the creature somewhere it cannot go.
    Ogre::Vector2 getPossessedWalkEnd() const;

    //! \brief Called on server side when the possessing player acts, facing yaw (in radians,
    //! 0 looking along +Y and growing counterclockwise). The creature attacks the closest enemy in
    //! front of it that it can reach with a skill ready. Failing that, a worker digs or claims the
    //! wall it faces, or claims the ground it stands on. With reinforce, a worker does not fight or
    //! dig: it claims (reinforces) the wall it faces, or claims the ground it stands on. Once per
    //! turn at most.
    void possessedAct(Ogre::Real yaw, bool reinforce);

protected:
    virtual void exportToPacket(ODPacket& os, const Seat* seat) const override;
    virtual void importFromPacket(ODPacket& is) override;
    virtual void exportToStream(std::ostream& os) const override;
    virtual bool importFromStream(std::istream& is) override;

    virtual void createMeshLocal(NodeType nt = NodeType::MTILES_NODE) override;
    virtual void destroyMeshLocal(NodeType nt = NodeType::MTILES_NODE) override;
    virtual void fireAddEntity(Seat* seat,  bool async, NodeType nt) override;
    virtual void fireRemoveEntity(Seat* seat,NodeType nt = NodeType::MTILES_NODE) override;
private:
    
    enum ForceAction
    {
        forcedActionNone,
        forcedActionSearchAction,
        forcedActionDigTile,
        forcedActionClaimTile,
        forcedActionClaimWallTile
    };

    void createMeshWeapons();
    void destroyMeshWeapons();

    //! \brief Returns the closest tile the creature could stand on, searching outwards from the
    //! tile it is on, or nullptr if there is none anywhere near.
    Tile* findClosestWalkableTile() const;

    //! \brief Server side. Moves the creature to the given tile without walking there, and tells
    //! the clients that can see it.
    void teleportToTile(Tile* tile);

    //! \brief Constructor for sending creatures through network. It should not be used in game.
    Creature(GameMap* gameMap);

    //! \brief Natural physical and magical attack and defense (without equipment)
    double mPhysicalDefense;
    double mMagicalDefense;
    double mElementDefense;

    //! \brief Strength modifiers (can be changed by effects like spells)
    double mModifierStrength;

    //! \brief The weapon the creature is holding in its left hand or nullptr if none. It will be set by a pointer
    //! managed by the game map and thus, should not be deleted by the creature class
    const Weapon* mWeaponL;

    //! \brief The weapon the creature is holding in its right hand or nullptr if none. It will be set by a pointer
    //! managed by the game map and thus, should not be deleted by the creature class
    const Weapon* mWeaponR;

    //! \brief The creatures home tile (where its bed is located)
    Tile *mHomeTile;

    //! Class name of the creature. The CreatureDefinition will be set from this name
    //! when the creature will be initialized
    std::string     mDefinitionString;
    //! \brief Pointer to the struct holding the general type of the creature with its values
    const CreatureDefinition* mDefinition;

    bool            mHasVisualDebuggingEntities;
    double          mWakefulness;
    double          mHunger;

    //! \brief The level of the creature
    unsigned int    mLevel;

    //! \brief The creature stats
    std::string     mHpString;
    double          mHp;
    double          mMaxHP;
    double          mExp;
    double          mGroundSpeed;
    double          mWaterSpeed;
    double          mLavaSpeed;

    //! \brief Workers only
    double          mDigRate;
    double          mClaimRate;

    //! \brief Counter to let the creature stay some turns after its death
    unsigned int    mDeathCounter;
    int             mJobCooldown;

    //! \brief At pay day, mGoldFee will be set to the creature fee and decreased when the creature gets gold
    int32_t         mGoldFee;
    //! \brief Gold carried by the creature that will be dropped if it gets killed
    int32_t         mGoldCarried;

    //! Skill type that will be dropped when the creature dies
    SkillType       mSkillTypeDropDeath;

    //! Weapon that will be dropped when the creature dies
    std::string     mWeaponDropDeath;

    CEGUI::Window*  mStatsWindow;
    int32_t         mNbTurnsWithoutBattle;

    //! \brief Every tiles within the creature sight radius, used for common actions.
    std::vector<Tile*>              mTilesWithinSightRadius;

    //! \brief Only visible tiles, not hidden for other tiles,
    //! used for actions linked to enemies.
    std::vector<Tile*>              mVisibleTiles;

    std::vector<GameEntity*>        mVisibleEnemyObjects;
    std::vector<GameEntity*>        mVisibleAlliedObjects;
    std::vector<GameEntity*>        mReachableAlliedObjects;
    std::vector<std::unique_ptr<CreatureAction>>    mActions;
    std::vector<Tile*>              mVisualDebugEntityTiles;

    //! \brief Contains the actions that have already been tested to avoid trying several times same action
    std::vector<CreatureActionType> mActionTry;

    GameEntity*                     mCarriedEntity;

    //! \brief The mood do not have to be computed at every turn. This cooldown will
    //! count how many turns the creature should wait before computing it
    int32_t                         mMoodCooldownTurns;

    //! \brief Mood value. Depending on this value, the creature will be in bad mood and
    //! might attack allied creatures or refuse to work or to go to combat
    CreatureMoodLevel               mMoodValue;
    //! \brief Last activity sent to the clients (server) or received from the server (client). The server
    //! compares it with the current one to know when to send an update.
    CreatureActivity                mActivity;
    //! \brief Mood points. Computed by the creature MoodModifiers. It is promoted to class variable for debug purposes and
    //! should not be used to check mood. If the mood is to be tested, mMoodValue should be used
    int32_t                         mMoodPoints;

    //! \brief Counts turns the creature is furious. If it stays like this for too long, it will become rogue
    int32_t                         mNbTurnFurious;

    //! \brief Represents the life value displayed on client side. We do not notify each HP change
    //! to avoid too many communication. But when mOverlayHealthValue changes, we will
    uint32_t                        mOverlayHealthValue;

    //! \brief Represents the mood of the creature. It is a bit array
    uint32_t                        mOverlayMoodValue;

    //! Used by the renderer to save this entity's overlay. It is its responsibility
    //! to allocate/delete this pointer
    CreatureOverlayStatus*          mOverlayStatus;

    //! Used on server side to indicate if a change that needs to be notified to the clients happened (like changing
    //! level or HP)
    bool                            mNeedFireRefresh;

    //! \brief Used on client side. When a creature is dropped, this cooldown will be set to a value > 0
    //! and decreased at each turn. Until it is > 0, the creature cannot be slapped. That's to avoid
    //! slapping creatures to death when dropping many.
    //! Note that this is done on client side and not checked on server side because it is just to be
    //! player friendly
    uint32_t                        mDropCooldown;

    //! \brief Speed modifier that will apply to both animation speed and move speed. If
    //! 1.0, it will be default speed
    double                          mSpeedModifier;

    //! \brief Counter when the creature is KO. If = 0, the creature is not KO.
    //! If > 0, the creature is temporary KO (after being drooped for example). Each
    //! turn, the counter will decrease and the creature will wake up when the counter
    //! reaches 0.
    //! If < 0, the creature is KO to death. The counter will increase each turn and
    //! if it reaches 0, the creature will die.
    //! While KO to death, if a kobold carries the creature to its bed, the counter will
    //! stop during the travel (and reset to 0 when the creature is dropped in its bed).
    int32_t                         mKoTurnCounter;

    //! \brief If nullptr, the creature is not in prison. If not, it is in the prison of
    //! the given seat
    Seat*                           mSeatPrison;

    //! \brief allows to know how many turns a creature has been tortured
    int32_t                         mNbTurnsTorture;

    //! \brief allows to know how many turns a creature has been in prison
    int32_t                         mNbTurnsPrison;

    //! \brief Counts the number of active slaps affecting the creature
    uint32_t                        mActiveSlapsCount;

    //! \brief Skills the creature can use
    std::vector<CreatureSkillData> mSkillData;

    //! \brief Turns left until the creature can attack again
    uint32_t mAttackRecoveryTurns = 0;
    //! \brief Turns the recovery after the last attack lasts in total (longest of warmup and cooldown)
    uint32_t mAttackRecoveryDuration = 0;
    //! \brief Number of attacks so far (wraps around), see getAttackRecoverySerial()
    uint32_t mAttackRecoverySerial = 0;
    //! \brief Experience progress received from the server. Only used on a client.
    double mExperienceProgress = 0.0;
    //! \brief Whether the progress values above were received from the server. Only used on a client.
    bool mHasProgressInformation = false;

    //! \brief See getPossessor(). Server side only.
    Player* mPossessor = nullptr;
    //! \brief The turn the possessing player last acted, so that they act once per turn at most
    int64_t mPossessionLastActionTurn = -1;

    //! \brief A sub-function called by doUpkeep() while the creature is possessed: pays the
    //! possession upkeep, and picks up and deposits gold where the creature stands.
    void doPossessedUpkeep();

    //! \brief The reason why the possession should end now, or an empty string if it can go on
    std::string getPossessionEndReason() const;

    //! \brief Attacks the closest enemy in front of the creature (facing is a unit vector), if one is
    //! within reach of a skill that is ready. Returns true if it attacked.
    bool possessedAttack(const Ogre::Vector2& facing);

    //! \brief Digs or claims the wall the creature faces, or claims the ground it stands on, if it
    //! is a worker that can. With reinforce, it never digs: it claims the wall rather than digging
    //! it. Returns true if it did something.
    bool possessedWork(const Ogre::Vector2& facing, bool reinforce);

    //! \brief A sub-function called by doTurn()
    //! This one checks if there is something prioritary to do (like fighting). If it is the case,
    //! it should empty the action list before adding what to do.
    void decidePrioritaryAction();

    //! \brief A sub-function called by doTurn()
    //! This functions will handle the creature idle action logic.
    //! \return true when another action should handled after that one.
    bool handleIdleAction();

    //! \brief Restores the creature's stats according to its current level
    void buildStats();

    void increaseHunger(double value);

    void computeMood();

    //! \brief Optional packet blocks, written only for clients that agreed to them. The mood is
    //! sent as unknown for creatures of non-allied seats.
    void exportMoodToPacket(ODPacket& os, const Seat* seat) const;
    void importMoodFromPacket(ODPacket& is);
    //! \brief The activity is sent as unknown for creatures of non-allied seats.
    void exportActivityToPacket(ODPacket& os, const Seat* seat) const;
    void importActivityFromPacket(ODPacket& is);
    void exportProgressToPacket(ODPacket& os, const Seat* seat) const;
    void importProgressFromPacket(ODPacket& is);

    void computeCreatureOverlayMoodValue();
};

#endif // CREATURE_H
