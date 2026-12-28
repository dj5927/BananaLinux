#pragma once
// Lower-screen frame mailbox, Linux ARM64 SPSC ABI prototype. GPL-3.0-only.
// BananaUI must own and initialize the mapping and remain the sole DRM owner.
// No device handles, network, filesystem paths or controller input are exposed.
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>

namespace tube {
constexpr std::size_t lowerWidth=640, lowerHeight=480, lowerPixels=lowerWidth*lowerHeight;
constexpr std::uint32_t mailboxVersion=1;
static_assert(std::atomic<std::uint32_t>::is_always_lock_free);
static_assert(std::atomic<std::uint64_t>::is_always_lock_free);

enum class SlotState:std::uint32_t { free=0, writing=1, ready=2, reading=3 };
struct alignas(64) FrameSlot {
    std::atomic<SlotState> state{SlotState::free};
    std::atomic<std::uint64_t> sequence{0};
    std::uint64_t generation=0;
    std::array<std::uint32_t,lowerPixels> pixels{};
};
static_assert(std::atomic<SlotState>::is_always_lock_free);

struct alignas(64) FrameMailbox {
    const std::uint32_t version=mailboxVersion,width=lowerWidth,height=lowerHeight;
    std::atomic<std::uint64_t> activeGeneration{0}; // owner only; zero means closed
    std::uint64_t lastOpened=0; // sole owner thread; generations never reused
    std::atomic<std::uint64_t> nextSequence{0}; // writer only
    std::array<FrameSlot,3> slots{};

    // The actual UI policy must verify single-screen game, no F menu or sleep,
    // and allocate a fresh mapping for a new process. Never reset live slots.
    bool open(std::uint64_t generation) noexcept {
        if(!generation||generation<=lastOpened)return false;
        std::uint64_t expected=0;
        if(!activeGeneration.compare_exchange_strong(expected,generation,std::memory_order_acq_rel))return false;
        lastOpened=generation;return true;
    }
    void close() noexcept {activeGeneration.store(0,std::memory_order_release);}
    bool valid() const noexcept {return version==mailboxVersion&&width==lowerWidth&&height==lowerHeight;}
    bool active(std::uint64_t generation) const noexcept {
        return generation!=0&&activeGeneration.load(std::memory_order_acquire)==generation;
    }
    // Writer never waits on the game/UI. If full, replace the oldest unread frame.
    bool publish(std::uint64_t generation,const std::uint32_t* pixels,std::size_t count) noexcept {
        if(!valid()||!pixels||count!=lowerPixels||!active(generation))return false;
        FrameSlot* slot=nullptr;
        for(auto& s:slots){
            auto expected=SlotState::free;
            if(s.state.compare_exchange_strong(expected,SlotState::writing,std::memory_order_acq_rel)){slot=&s;break;}
        }
        if(!slot){
            FrameSlot* oldest=nullptr;auto seq=std::numeric_limits<std::uint64_t>::max();
            for(auto& s:slots)if(s.state.load(std::memory_order_acquire)==SlotState::ready){
                auto v=s.sequence.load(std::memory_order_relaxed);if(v<seq){seq=v;oldest=&s;}
            }
            if(oldest){auto expected=SlotState::ready;if(oldest->state.compare_exchange_strong(expected,SlotState::writing,std::memory_order_acq_rel))slot=oldest;}
        }
        if(!slot)return false;
        std::memcpy(slot->pixels.data(),pixels,lowerPixels*sizeof(std::uint32_t));
        slot->generation=generation;
        slot->sequence.store(nextSequence.fetch_add(1,std::memory_order_relaxed)+1,std::memory_order_relaxed);
        if(!active(generation)){slot->state.store(SlotState::free,std::memory_order_release);return false;}
        slot->state.store(SlotState::ready,std::memory_order_release);
        return true;
    }
    // Reader copies one frame into its private buffer; UI may render it ONLY
    // when this returns true and the owner still permits the generation.
    bool readLatest(std::uint64_t generation,std::uint32_t* pixels,std::size_t count,std::uint64_t& last) noexcept {
        if(!valid()||!pixels||count!=lowerPixels||!active(generation))return false;
        FrameSlot* newest=nullptr;auto seq=last;
        for(auto& s:slots)if(s.state.load(std::memory_order_acquire)==SlotState::ready){
            auto v=s.sequence.load(std::memory_order_relaxed);if(v>seq){seq=v;newest=&s;}
        }
        if(!newest)return false;
        auto expected=SlotState::ready;
        if(!newest->state.compare_exchange_strong(expected,SlotState::reading,std::memory_order_acq_rel))return false;
        seq=newest->sequence.load(std::memory_order_relaxed);
        bool ok=seq>last&&newest->generation==generation&&active(generation);
        if(ok)std::memcpy(pixels,newest->pixels.data(),lowerPixels*sizeof(std::uint32_t));
        newest->state.store(SlotState::free,std::memory_order_release);
        if(!ok||!active(generation))return false;
        last=seq;return true;
    }
};
static_assert(sizeof(FrameMailbox)<4*1024*1024,"lower IPC must remain below 4 MiB");
}
